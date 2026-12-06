#!/usr/bin/env python3
"""Gera, a partir de data.js e condos.js, o SEO estático do site Prime House:
  - casa/<id>/index.html        (title, description, canonical, Open Graph, JSON-LD e bloco estático)
  - condominio/<id>/index.html  (idem, com lista de casas)
  - index.html                  (título/descrição/JSON-LD da home e lista <noscript> de links)
  - sitemap.xml e robots.txt
Rodar na raiz do site depois de cada casa nova:  python3 scripts/gerar_seo.py
Idempotente. O lastmod de cada URL só muda quando os dados daquela casa/condomínio mudam
(estado em scripts/sitemap-estado.json)."""
import json, re, html, hashlib, subprocess, datetime, pathlib, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
BASE = "https://primehousebelem.com.br"
HOJE = datetime.date.today().isoformat()
ESTADO_F = ROOT / "scripts" / "sitemap-estado.json"
esc = lambda s: html.escape(str(s), quote=True)
REDIRECTS = {"casa-mayra-oasis-1500000": "casa-oasis-1500000"}  # slug antigo continha nome de parceira
PROIBIDAS = ["fábio", "fabio", "alto padrão", "médio e alto padrão", "discrição", "não trabalhamos com volume",
             "tudo incluso", "mafra", "mayra", "blasco", "corimovel", "liliane"]

def brl(v):
    return "R$ " + f"{int(v):,}".replace(",", ".")

def m2(a):
    return str(a).replace(".", ",")

# ---------- dados ----------
def load_casas():
    s = (ROOT / "data.js").read_text(encoding="utf-8")
    m = re.search(r"const CASAS=(\[.*?\]);\n", s, re.S)
    return json.loads(m.group(1))

def load_conds():
    js = (ROOT / "condos.js").read_text(encoding="utf-8")
    node = "const f=new Function(require('fs').readFileSync(0,'utf8')+';return CONDS;');process.stdout.write(JSON.stringify(f()))"
    out = subprocess.run(["node", "-e", node], input=js, capture_output=True, text=True, check=True).stdout
    return json.loads(out)

# ---------- textos ----------
def local(c):
    b = c.get("bairro") or ""
    return f"{b}, {c['cidade']}" if b and b != "Centro" and b != c["cidade"] else c["cidade"]

def brief(c):
    q, s = c.get("q"), c.get("s")
    if q and s:
        b = f"{s} suíte{'s' if s > 1 else ''}" if s == q else f"{q} quartos ({s} suíte{'s' if s > 1 else ''})"
    elif q:
        b = f"{q} quarto{'s' if q > 1 else ''}"
    elif s:
        b = f"{s} suíte{'s' if s > 1 else ''}"
    else:
        b = ""
    if c.get("area"):
        b = (b + " · " if b else "") + f"{m2(c['area'])} m²"
    return b

def casa_title(c, extra=""):
    b = brief(c)
    t = f"Casa à venda no {c['cond']}, {c['cidade']}" + (f" · {b}" if b else "") + f" · {brl(c['valor'])}"
    return t + extra + " | Prime House"

def casa_desc(c, usados=()):
    partes = []
    if c.get("q"):
        partes.append(f"{c['q']} quartos" + (f", {c['s']} suíte{'s' if c['s'] > 1 else ''}" if c.get("s") else ""))
    elif c.get("s"):
        partes.append(f"{c['s']} suíte{'s' if c['s'] > 1 else ''}")
    if c.get("area"):
        partes.append(f"{m2(c['area'])} m²")
    if c.get("vagas"):
        partes.append(f"{c['vagas']} vaga{'s' if c['vagas'] > 1 else ''}")
    dif = [d for d in (c.get("dif") or [])][:2]
    def mont(pp, dd):
        base = f"Casa à venda no {c['cond']}, {local(c)}"
        corpo = ", ".join(pp + dd)
        return f"{base}: {corpo}. {brl(c['valor'])}. Fale com o corretor." if corpo else f"{base}. {brl(c['valor'])}. Fale com o corretor."
    todos = [d for d in (c.get("dif") or [])]
    primeira = None
    for dd in (dif, todos[-2:], todos[:1], todos[-1:], todos[1:3], []):
        d = mont(partes, dd)
        if len(d) <= 160:
            primeira = primeira or d
            if d not in usados:
                return d
    if primeira:
        return primeira
    return mont(partes[:2], [])[:160]

def corta(text, n=160):
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= n:
        return text
    cut = text[: n - 1]
    # prefere terminar em ponto final
    p = cut.rfind(". ")
    if p > 60:
        return cut[: p + 1]
    return cut.rsplit(" ", 1)[0].rstrip(",;:") + "…"

# ---------- páginas ----------
HEAD_COMUM = '''<link rel="icon" type="image/png" sizes="32x32" href="favicon.png">
<link rel="icon" type="image/png" sizes="192x192" href="favicon-192.png">
<link rel="apple-touch-icon" href="apple-touch-icon.png">'''
LEAFLET_CSS = '<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css" integrity="sha256-p4NxAoJBhIIN+hmNHrzRCf9tD/miZyoHS5obTRR9BMY=" crossorigin="">'
SCRIPTS = '<script src="data.js"></script><script src="condos.js"></script><script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js" integrity="sha256-20nQCchB9co0qIjJZRGuk2/Z9VM+kNiyxNV1lvTlZBo=" crossorigin=""></script><script src="site.js"></script><script src="extras.js"></script>'

def head(title, desc, url, og, og_type, ld, css_extra, og_alt=""):
    return f'''<!doctype html><html lang="pt-BR"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<meta name="robots" content="index, follow, max-image-preview:large">
<meta name="ph-seo" content="static">
<link rel="canonical" href="{url}">
<base href="/">
{HEAD_COMUM}
<meta property="og:type" content="{og_type}">
<meta property="og:site_name" content="Prime House">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:image" content="{og}">
<meta property="og:image:alt" content="{esc(og_alt)}">
<meta property="og:url" content="{url}">
<meta property="og:locale" content="pt_BR">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{esc(title)}">
<meta name="twitter:description" content="{esc(desc)}">
<meta name="twitter:image" content="{og}">
{LEAFLET_CSS}
<link rel="stylesheet" href="style.css">
{css_extra}<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>
</head><body>
'''

def casa_page(c, title, desc):
    cid = c["id"]
    url = f"{BASE}/casa/{cid}/"
    og = f"{BASE}/{c['img'][0]}"
    nome = f"Casa no {c['cond']}, {local(c)}"
    ld = {
        "@context": "https://schema.org",
        "@type": ["SingleFamilyResidence", "Product"],
        "name": nome,
        "description": c["desc"],
        "image": [f"{BASE}/{i}" for i in c["img"][:6]],
        "url": url,
        "address": {"@type": "PostalAddress", "addressLocality": c["cidade"], "addressRegion": "PA", "addressCountry": "BR"},
        "offers": {"@type": "Offer", "price": c["valor"], "priceCurrency": "BRL",
                   "availability": "https://schema.org/InStock", "url": url,
                   "seller": {"@type": "RealEstateAgent", "name": "Prime House", "url": BASE + "/"}},
        "brand": {"@type": "RealEstateAgent", "name": "Prime House", "url": BASE + "/"},
    }
    if c.get("bairro") and c["bairro"] != "Centro":
        ld["address"]["streetAddress"] = c["bairro"]
    if c.get("area"):
        ld["floorSize"] = {"@type": "QuantitativeValue", "value": c["area"], "unitCode": "MTK"}
    if c.get("q"):
        ld["numberOfRooms"] = c["q"]
        ld["numberOfBedrooms"] = c["q"]
    if c.get("s"):
        ld["numberOfBathroomsTotal"] = c["s"]
    stats = []
    if c.get("area"): stats.append(f"<li>Construção: {m2(c['area'])} m²</li>")
    if c.get("q"): stats.append(f"<li>Quartos: {c['q']}</li>")
    if c.get("s"): stats.append(f"<li>Suítes: {c['s']}</li>")
    if c.get("vagas"): stats.append(f"<li>Vagas: {c['vagas']}</li>")
    dif = "".join(f"<li>{esc(d[:1].upper() + d[1:])}</li>" for d in (c.get("dif") or []))
    estatico = f'''<div class="ph-static"><h1>Casa no {esc(c['cond'])}</h1>
<p>{esc(local(c))} · {brl(c['valor'])}</p>
<img src="{esc(c['img'][0])}" alt="Casa no {esc(c['cond'])}" width="800">
<p>{esc(c['desc'])}</p>
<ul>{''.join(stats)}</ul>{('<h2>Diferenciais da casa</h2><ul>' + dif + '</ul>') if dif else ''}
<p>Fale com o corretor da Prime House · CRECI 9493 · WhatsApp (91) 98010-1026. <a href="/">Ver todas as casas</a></p></div>'''
    return (head(title, desc, url, og, "article", ld, '<link rel="stylesheet" href="parallax.css">\n', nome)
            + f'<script>window.PH_CASA_ID="{cid}";</script>\n{SCRIPTS}\n<main class="wrap detail" id="det">{estatico}</main>\n'
            + '<script>PH.mountCasaPage();</script><script src="parallax.js" defer></script>\n</body></html>\n')

def condo_page(c, casas_c, title, desc):
    cid = c["id"]
    url = f"{BASE}/condominio/{cid}/"
    fotos = c.get("fotosAreasComuns") or []
    og = f"{BASE}/{fotos[0]['src']}" if fotos else f"{BASE}/img/og-prime-house.jpg"
    ld = {"@context": "https://schema.org", "@type": "Place", "name": c["nome"], "description": c.get("resumo") or desc,
          "url": url, "image": og,
          "address": {"@type": "PostalAddress", "addressLocality": c["cidade"], "addressRegion": "PA", "addressCountry": "BR"}}
    if c.get("local"):
        ld["address"]["streetAddress"] = c["local"].split("—")[0].strip()
    if c.get("lat") and c.get("lng"):
        ld["geo"] = {"@type": "GeoCoordinates", "latitude": c["lat"], "longitude": c["lng"]}
    lis = "".join(f'<li><a href="/casa/{h["id"]}/">Casa no {esc(h["cond"])}, {esc(local(h))}{(" · " + esc(brief(h))) if brief(h) else ""} · {brl(h["valor"])}</a></li>'
                  for h in sorted(casas_c, key=lambda x: x["valor"]))
    estatico = f'''<div class="ph-static"><h1>{esc(c['nome'])}</h1>
<p>{esc(c['cidade'])}{(' · ' + esc(c['bairro'])) if c.get('bairro') else ''}</p>
<p>{esc(c.get('resumo') or '')}</p>
{('<h2>Casas à venda neste condomínio</h2><ul>' + lis + '</ul>') if lis else ''}
<p>Fale com o corretor da Prime House · CRECI 9493 · WhatsApp (91) 98010-1026. <a href="/">Ver todas as casas</a></p></div>'''
    return (head(title, desc, url, og, "website", ld, "\n", c["nome"])
            + f'<script>window.PH_CONDO_ID="{cid}";</script>\n{SCRIPTS}\n<main class="wrap detail" id="det">{estatico}</main>\n'
            + '<script>PH.mountCondoPage();</script>\n</body></html>\n')

# ---------- home ----------
GSC_TAG = '<meta name="google-site-verification" content="sGXqxqmn7jc0vuZthDnsGmqrnFCHw3tOYN5KUzs8oew" />'  # Search Console (não remover)
HOME_TITLE = "Casas em condomínio à venda em Belém e Ananindeua | Prime House"
HOME_DESC = "Casas à venda em condomínios fechados de Belém, Ananindeua e Marituba, com fotos, preços e mapa. Fale com o corretor da Prime House (CRECI 9493)."
HOME_LD = {"@context": "https://schema.org", "@type": "RealEstateAgent", "name": "Prime House", "url": BASE + "/",
           "image": BASE + "/img/og-prime-house.jpg", "logo": BASE + "/favicon-192.png",
           "telephone": "+55 91 98010-1026",
           "description": "Casas à venda em condomínios fechados de Belém, Ananindeua e Marituba.",
           "address": {"@type": "PostalAddress", "addressLocality": "Belém", "addressRegion": "PA", "addressCountry": "BR"},
           "areaServed": [{"@type": "City", "name": n} for n in ("Belém", "Ananindeua", "Marituba")],
           "identifier": "CRECI 9493"}

def atualiza_home(casas, conds):
    p = ROOT / "index.html"
    s = p.read_text(encoding="utf-8")
    s = re.sub(r"<title>.*?</title>", lambda m: f"<title>{esc(HOME_TITLE)}</title>", s, count=1, flags=re.S)
    def setmeta(s, attr, key, val):
        pat = re.compile(r'<meta %s="%s" content="[^"]*">' % (attr, re.escape(key)))
        new = f'<meta {attr}="{key}" content="{esc(val)}">'
        return pat.sub(lambda m: new, s, count=1) if pat.search(s) else s.replace("</title>", "</title>" + new, 1)
    for a, k, v in (("name", "description", HOME_DESC), ("property", "og:title", HOME_TITLE), ("property", "og:description", HOME_DESC),
                    ("name", "twitter:title", HOME_TITLE), ("name", "twitter:description", HOME_DESC)):
        s = setmeta(s, a, k, v)
    if 'name="robots"' not in s:
        s = s.replace('<link rel="canonical"', '<meta name="robots" content="index, follow, max-image-preview:large"><link rel="canonical"', 1)
    s = re.sub(r'<meta name="google-site-verification"[^>]*>', '', s)
    s = s.replace("<head>", "<head>" + GSC_TAG, 1) if "<head>" in s else s
    ld = f'<script type="application/ld+json">{json.dumps(HOME_LD, ensure_ascii=False)}</script>'
    s = re.sub(r'<script type="application/ld\+json">.*?</script>', lambda m: ld, s, count=1, flags=re.S)
    cond_lis = "".join(f'<li><a href="/condominio/{c["id"]}/">{esc(c["nome"])} · {esc(c["cidade"])}</a></li>' for c in conds)
    casa_lis = "".join(f'<li><a href="/casa/{h["id"]}/">Casa no {esc(h["cond"])}, {esc(local(h))}{(" · " + esc(brief(h))) if brief(h) else ""} · {brl(h["valor"])}</a></li>'
                       for h in sorted(casas, key=lambda x: x["valor"]))
    bloco = (f'<!--ph-seo-links--><noscript><section class="wrap"><h2>Casas à venda em condomínios fechados</h2><ul>{casa_lis}</ul>'
             f'<h2>Condomínios</h2><ul>{cond_lis}</ul></section></noscript><!--/ph-seo-links-->')
    if "<!--ph-seo-links-->" in s:
        s = re.sub(r"<!--ph-seo-links-->.*?<!--/ph-seo-links-->", lambda m: bloco, s, flags=re.S)
    else:
        s = s.replace("</body>", bloco + "\n</body>", 1)
    p.write_text(s, encoding="utf-8")

# ---------- sitemap ----------
def git_data(path, add=True):
    args = ["git", "log", "--format=%cs"] + (["--diff-filter=A"] if add else ["-1"]) + ["--", str(path)]
    out = subprocess.run(args, cwd=ROOT, capture_output=True, text=True).stdout.split()
    return out[-1] if out else HOJE

def main():
    casas, conds = load_casas(), load_conds()
    estado = json.loads(ESTADO_F.read_text()) if ESTADO_F.exists() else {}
    # títulos únicos
    titulos, usados = {}, {}
    for c in casas:
        t = casa_title(c)
        if t in usados:
            t = casa_title(c, f" · {local(c).split(',')[0]}") if local(c) != c["cidade"] else casa_title(c, f" · {c['cidade']}")
        k = t
        n = 2
        while k in usados:
            k = t.replace(" | Prime House", f" · opção {n} | Prime House"); n += 1
        usados[k] = c["id"]; titulos[c["id"]] = k
    descs, dvistos = {}, {}
    for c in casas:
        d = casa_desc(c, dvistos)
        dvistos.setdefault(d, []).append(c["id"]); descs[c["id"]] = d
    duplic = {d: ids for d, ids in dvistos.items() if len(ids) > 1}
    (ROOT / "casa").mkdir(exist_ok=True)
    urls = []
    for c in casas:
        pg = casa_page(c, titulos[c["id"]], descs[c["id"]])
        d = ROOT / "casa" / c["id"]; d.mkdir(parents=True, exist_ok=True)
        (d / "index.html").write_text(pg, encoding="utf-8")
        h = hashlib.sha1(json.dumps(c, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:12]
        e = estado.get("casa/" + c["id"])
        if not e:
            e = {"h": h, "d": git_data(f"casa/{c['id']}/index.html")}
        elif e["h"] != h:
            e = {"h": h, "d": HOJE}
        estado["casa/" + c["id"]] = e
        urls.append((f"/casa/{c['id']}/", e["d"], "0.7"))
    for k in list(estado):
        if k.startswith("casa/") and k[5:] not in {c["id"] for c in casas}:
            del estado[k]
    for cd in conds:
        hs = [h for h in casas if h["cond"] in (cd.get("casas") or [])]
        resumo = cd.get("resumo") or f"Condomínio {cd['nome']}, em {cd.get('bairro') or cd['cidade']}, {cd['cidade']}."
        title = f"{cd['nome']}: casas à venda em condomínio · {cd['cidade']} | Prime House"
        desc = corta(resumo, 130) + (f" {len(hs)} casa{'s' if len(hs) > 1 else ''} à venda." if hs else "")
        desc = corta(desc, 160)
        d = ROOT / "condominio" / cd["id"]; d.mkdir(parents=True, exist_ok=True)
        (d / "index.html").write_text(condo_page(cd, hs, title, desc), encoding="utf-8")
        h = hashlib.sha1(json.dumps([cd.get("resumo"), cd.get("nome"), [x["id"] for x in hs]], ensure_ascii=False).encode()).hexdigest()[:12]
        e = estado.get("condominio/" + cd["id"])
        if not e:
            e = {"h": h, "d": git_data(f"condominio/{cd['id']}/index.html")}
        elif e["h"] != h:
            e = {"h": h, "d": HOJE}
        estado["condominio/" + cd["id"]] = e
        urls.append((f"/condominio/{cd['id']}/", e["d"], "0.6"))
    atualiza_home(casas, conds)
    # redirecionamentos de URLs antigas (slug renomeado), fora do sitemap e sem indexação
    for velho, novo in REDIRECTS.items():
        if novo in {c["id"] for c in casas}:
            d = ROOT / "casa" / velho; d.mkdir(parents=True, exist_ok=True)
            u = f"{BASE}/casa/{novo}/"
            (d / "index.html").write_text(f'<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><title>Página movida | Prime House</title><meta name="robots" content="noindex"><link rel="canonical" href="{u}"><meta http-equiv="refresh" content="0; url={u}"></head><body><p>Esta página mudou: <a href="{u}">ver a casa</a>.</p></body></html>\n', encoding="utf-8")
    ult = max([u[1] for u in urls] or [HOJE])
    fixas = [("/", ult, "1.0"), ("/condominios.html", ult, "0.8"),
             ("/anuncie.html", git_data("anuncie.html", False), "0.5"), ("/privacidade.html", git_data("privacidade.html", False), "0.3")]
    linhas = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for loc, lm, pr in fixas + urls:
        linhas.append(f"  <url><loc>{BASE}{loc}</loc><lastmod>{lm}</lastmod><priority>{pr}</priority></url>")
    linhas.append("</urlset>")
    (ROOT / "sitemap.xml").write_text("\n".join(linhas) + "\n", encoding="utf-8")
    (ROOT / "robots.txt").write_text(f"User-agent: *\nAllow: /\n\nSitemap: {BASE}/sitemap.xml\n", encoding="utf-8")
    ESTADO_F.write_text(json.dumps(estado, ensure_ascii=False, indent=0, sort_keys=True))
    print(f"casas={len(casas)} condominios={len(conds)} urls_sitemap={len(fixas) + len(urls)} descricoes_repetidas={len(duplic)}")
    # trava de termos proibidos nos arquivos gerados
    ruins = []
    for f in [ROOT / "index.html", ROOT / "sitemap.xml"] + [x for x in (ROOT / "casa").glob("*/index.html") if x.parent.name not in REDIRECTS] + list((ROOT / "condominio").glob("*/index.html")):
        t = f.read_text(encoding="utf-8").lower()
        # o rodapé e textos de venda já existentes são conferidos aqui também
        for w in PROIBIDAS:
            if w in t:
                ruins.append((str(f.relative_to(ROOT)), w))
    if ruins:
        print("ATENÇÃO termos proibidos:", ruins[:20], len(ruins)); sys.exit(2)

if __name__ == "__main__":
    main()
