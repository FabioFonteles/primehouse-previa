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
sys.path.insert(0, str(ROOT / "scripts"))
import seo_buscas as SB  # landing pages, miniaturas, links internos e 404
BASE = "https://primehousebelem.com.br"
HOJE = datetime.date.today().isoformat()
ESTADO_F = ROOT / "scripts" / "sitemap-estado.json"
esc = lambda s: html.escape(str(s), quote=True)
TEMPLATE_V = "2026-12-07"  # mude ao alterar o modelo das páginas: atualiza o lastmod de todas no sitemap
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
LEAFLET_CSS = ''  # Leaflet é carregado sob demanda pelo site.js, só quando o mapa chega perto da tela
SCRIPTS = '<script src="data.js"></script><script src="condos.js"></script><script src="thumbs.js"></script><script src="site.js"></script><script src="extras.js"></script>'

def head(title, desc, url, og, og_type, ld, css_extra, og_alt="", robots="index, follow, max-image-preview:large"):
    return f'''<!doctype html><html lang="pt-BR"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<meta name="robots" content="{robots}">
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
<link rel="stylesheet" href="style.css">
{css_extra}<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>
</head><body>
'''

AGENTE_ID = BASE + "/#prime-house"
AGENTE_REF = {"@type": "RealEstateAgent", "@id": AGENTE_ID, "name": "Prime House", "url": BASE + "/"}

def grafo(*nodes):
    return {"@context": "https://schema.org", "@graph": list(nodes)}

def related_html(blocos, tags):
    """blocos: [(h2, [li_html,...])]; tags: [(texto, url)]"""
    partes = []
    for h2, lis in blocos:
        if lis:
            partes.append(f"<h2>{esc(h2)}</h2><ul>{''.join(lis)}</ul>")
    if tags:
        partes.append('<h2>Buscar casas parecidas</h2><ul class="ph-tags">' + "".join(f'<li><a href="{u}">{esc(t)}</a></li>' for t, u in tags) + "</ul>")
    return f'<section class="wrap ph-related" aria-label="Mais casas">{"".join(partes)}</section>\n' if partes else ""

def casa_page(c, title, desc, ctx):
    cid = c["id"]
    url = f"{BASE}/casa/{cid}/"
    og = f"{BASE}/{c['img'][0]}"
    nome = f"Casa no {c['cond']}, {local(c)}"
    res = {
        "@type": ["SingleFamilyResidence", "Product"],
        "@id": url + "#casa",
        "name": nome,
        "description": c["desc"],
        "image": [f"{BASE}/{i}" for i in c["img"][:6]],
        "url": url,
        "address": {"@type": "PostalAddress", "addressLocality": c["cidade"], "addressRegion": "PA", "addressCountry": "BR"},
        "offers": {"@type": "Offer", "price": c["valor"], "priceCurrency": "BRL",
                   "availability": "https://schema.org/InStock", "url": url,
                   "businessFunction": "http://purl.org/goodrelations/v1#Sell",
                   "seller": AGENTE_REF},
        "brand": {"@type": "Brand", "name": "Prime House"},
    }
    if c.get("bairro") and c["bairro"] != "Centro":
        res["address"]["streetAddress"] = c["bairro"]
    if c.get("area"):
        res["floorSize"] = {"@type": "QuantitativeValue", "value": c["area"], "unitCode": "MTK"}
    if c.get("q"):
        res["numberOfRooms"] = c["q"]
        res["numberOfBedrooms"] = c["q"]
    if c.get("s"):
        res["numberOfBathroomsTotal"] = c["s"]
    cd = ctx["cond_of"].get(c["cond"])
    if cd and cd.get("lat") and cd.get("lng"):
        res["geo"] = {"@type": "GeoCoordinates", "latitude": cd["lat"], "longitude": cd["lng"]}
    trilha = [("Início", "/")]
    lp_cid = ctx["lp_by_slug"].get(SB.fold(c["cidade"]).replace(" ", "-"))
    if lp_cid:
        trilha.append((f"Casas em {c['cidade']}", lp_cid["url"]))
    if cd:
        trilha.append((cd["nome"], f"/condominio/{cd['id']}/"))
    trilha.append((f"Casa de {brl(c['valor'])}", f"/casa/{cid}/"))
    ld = grafo(res, SB.crumbs_ld(BASE, trilha))
    stats = []
    if c.get("area"): stats.append(f"<li>Construção: {m2(c['area'])} m²</li>")
    if c.get("q"): stats.append(f"<li>Quartos: {c['q']}</li>")
    if c.get("s"): stats.append(f"<li>Suítes: {c['s']}</li>")
    if c.get("vagas"): stats.append(f"<li>Vagas: {c['vagas']}</li>")
    dif = "".join(f"<li>{esc(d[:1].upper() + d[1:])}</li>" for d in (c.get("dif") or []))
    w, h = ctx["dims"].get(c["img"][0], (1200, 900))
    estatico = (f'<div class="ph-static">{SB.crumbs_html(trilha)}<h1>Casa no {esc(c["cond"])}</h1>\n'
                f'<p>{esc(local(c))} · {brl(c["valor"])}</p>\n'
                f'<img src="{esc(c["img"][0])}" alt="Casa à venda no {esc(c["cond"])}, {esc(local(c))}" width="{w}" height="{h}" fetchpriority="high">\n'
                f'<p>{esc(c["desc"])}</p>\n'
                f'<ul>{"".join(stats)}</ul>' + (('<h2>Diferenciais da casa</h2><ul>' + dif + '</ul>') if dif else '') + '\n'
                '<p>Fale com o corretor da Prime House · CRECI 9493 · WhatsApp (91) 98010-1026. <a href="/">Ver todas as casas</a></p></div>')
    mesmo = sorted([x for x in ctx["casas"] if x["cond"] == c["cond"] and x["id"] != cid], key=lambda x: abs(x["valor"] - c["valor"]))[:6]
    faixa = next((d for d in ctx["lps"] if d["grupo"] == "preco" and any(x["id"] == cid for x in d["casas"])), None)
    pares = []
    if faixa:
        pares = sorted([x for x in faixa["casas"] if x["cond"] != c["cond"] and x["cidade"] == c["cidade"]], key=lambda x: abs(x["valor"] - c["valor"]))[:4]
    li = lambda x: SB.casa_li(x, brl, local, brief)
    blocos = [(f"Outras casas no {c['cond']}", [li(x) for x in sorted(mesmo, key=lambda x: x["valor"])]),
              (f"Casas em outros condomínios de {c['cidade']} na mesma faixa de preço", [li(x) for x in sorted(pares, key=lambda x: x["valor"])])]
    tags = [(d["h1"], d["url"]) for d in ctx["lps"] if any(x["id"] == cid for x in d["casas"])]
    if cd:
        tags.insert(0, (f"Condomínio {cd['nome']}", f"/condominio/{cd['id']}/"))
    return (head(title, desc, url, og, "article", ld, '<link rel="stylesheet" href="parallax.css">\n', nome)
            + f'<script>window.PH_CASA_ID="{cid}";</script>\n{SCRIPTS}\n<main class="wrap detail" id="det">{estatico}</main>\n'
            + related_html(blocos, tags)
            + '<script>PH.mountCasaPage();</script><script src="parallax.js" defer></script>\n</body></html>\n')

def condo_page(c, casas_c, title, desc, ctx):
    cid = c["id"]
    url = f"{BASE}/condominio/{cid}/"
    fotos = c.get("fotosAreasComuns") or []
    og = f"{BASE}/{fotos[0]['src']}" if fotos else f"{BASE}/img/og-prime-house.jpg"
    place = {"@type": ["Place", "Residence"], "@id": url + "#condominio", "name": c["nome"], "description": c.get("resumo") or desc,
             "url": url, "image": og,
             "address": {"@type": "PostalAddress", "addressLocality": c["cidade"], "addressRegion": "PA", "addressCountry": "BR"}}
    if c.get("local"):
        place["address"]["streetAddress"] = c["local"].split("—")[0].strip()
    if c.get("lat") and c.get("lng"):
        place["geo"] = {"@type": "GeoCoordinates", "latitude": c["lat"], "longitude": c["lng"]}
    if c.get("maps"):
        place["hasMap"] = c["maps"]
    trilha = [("Início", "/"), ("Condomínios", "/condominios.html"), (c["nome"], f"/condominio/{cid}/")]
    nodes = [place, SB.crumbs_ld(BASE, trilha)]
    hs = sorted(casas_c, key=lambda x: x["valor"])
    if hs:
        nodes.append({"@type": "ItemList", "name": f"Casas à venda no {c['nome']}", "numberOfItems": len(hs),
                      "itemListElement": [{"@type": "ListItem", "position": i + 1, "url": f"{BASE}/casa/{h['id']}/",
                                           "name": f"Casa no {h['cond']} · {brl(h['valor'])}"} for i, h in enumerate(hs)]})
    ld = grafo(*nodes)
    lis = "".join(SB.casa_li(h, brl, local, brief) for h in hs)
    estatico = (f'<div class="ph-static">{SB.crumbs_html(trilha)}<h1>{esc(c["nome"])}</h1>\n'
                f'<p>{esc(c["cidade"])}' + ((' · ' + esc(c['bairro'])) if c.get('bairro') else '') + '</p>\n'
                f'<p>{esc(c.get("resumo") or "")}</p>\n'
                + (('<h2>Casas à venda neste condomínio</h2><ul>' + lis + '</ul>') if lis else '') + '\n'
                '<p>Fale com o corretor da Prime House · CRECI 9493 · WhatsApp (91) 98010-1026. <a href="/">Ver todas as casas</a></p></div>')
    ids = {h["id"] for h in hs}
    tags = [(d["h1"], d["url"]) for d in ctx["lps"] if d["grupo"] in ("cidade", "regiao") and ids & {x["id"] for x in d["casas"]}]
    if not tags:
        tags = [(d["h1"], d["url"]) for d in ctx["lps"] if d["grupo"] == "cidade" and d["nome"] == c["cidade"]]
    outros = [o for o in ctx["conds"] if o["cidade"] == c["cidade"] and o["id"] != cid and ctx["ncasas"].get(o["id"])]
    outros = sorted(outros, key=lambda o: -ctx["ncasas"][o["id"]])[:8]
    blocos = [(f"Outros condomínios em {c['cidade']}", [f'<li><a href="/condominio/{o["id"]}/">{esc(o["nome"])}'
               + ((" · " + esc(o["bairro"])) if o.get("bairro") else "") + f' · {SB.plural(ctx["ncasas"][o["id"]], "casa", "casas")} à venda</a></li>' for o in outros])]
    return (head(title, desc, url, og, "website", ld, "\n", c["nome"])
            + f'<script>window.PH_CONDO_ID="{cid}";</script>\n{SCRIPTS}\n<main class="wrap detail" id="det">{estatico}</main>\n'
            + related_html(blocos, tags)
            + '<script>PH.mountCondoPage();</script>\n</body></html>\n')

LP_JS = ("<script>(()=>{const el=document.getElementById('lp-grid');if(!el||!window.PH||!PH.cardHTML)return;"
         "const ids=(el.dataset.ids||'').split(' ');const H=PH.houses();const m=new Map(H.map(h=>[h.id,h]));"
         "const r=ids.map(i=>m.get(i)).filter(Boolean);if(r.length)el.innerHTML=r.map(PH.cardHTML).join('');})();</script>")

def lp_page(d, ctx):
    url = BASE + d["url"]
    hs = d["casas"]
    p1, p2, p3, desc, top = SB.lp_textos(d, brl)
    d["desc_final"] = desc
    trilha = [("Início", "/"), ("Buscar casas", f"/{SB.LP_DIR}/"), (d["nome"], d["url"])]
    itens = {"@type": "ItemList", "name": d["h1"], "numberOfItems": len(hs),
             "itemListElement": [{"@type": "ListItem", "position": i + 1, "url": f"{BASE}/casa/{h['id']}/",
                                  "name": f"Casa no {h['cond']}, {local(h)} · {brl(h['valor'])}"} for i, h in enumerate(hs)]}
    page = {"@type": "CollectionPage", "@id": url, "url": url, "name": d["title"].replace(" | Prime House", ""), "description": desc,
            "inLanguage": "pt-BR", "isPartOf": {"@type": "WebSite", "@id": BASE + "/#site"}, "about": AGENTE_REF, "mainEntity": itens}
    ld = grafo(page, SB.crumbs_ld(BASE, trilha))
    og = f"{BASE}/{hs[0]['img'][0]}" if hs and hs[0].get("img") else f"{BASE}/img/og-prime-house.jpg"
    lis = "".join(SB.casa_li(h, brl, local, brief) for h in hs)
    conds_lis = "".join(
        (f'<li><a href="/condominio/{ctx["cond_of"][n]["id"]}/">{esc(n)} · {SB.plural(k, "casa", "casas")}</a></li>' if n in ctx["cond_of"]
         else f"<li>{esc(n)} · {SB.plural(k, 'casa', 'casas')}</li>")
        for n, k in top)
    mesmos = [x for x in ctx["lps"] if x["slug"] != d["slug"] and x["grupo"] == d["grupo"]]
    outros = [x for x in ctx["lps"] if x["slug"] != d["slug"] and x["grupo"] != d["grupo"]]
    tags = "".join(f'<li><a href="{x["url"]}">{esc(x["h1"])}</a></li>' for x in mesmos + outros)
    corpo = (f'<main class="section wrap ph-lp">{SB.crumbs_html(trilha)}\n'
             f'<div class="section-head"><div><div class="eyebrow">{esc(d["eyebrow"])}</div><h1>{esc(d["h1"])}</h1>\n'
             f'<div class="lp-intro"><p>{esc(p1)}</p><p>{esc(p2)}</p><p>{esc(p3)}</p></div></div><small>{SB.plural(len(hs), "imóvel", "imóveis")} na seleção</small></div>\n'
             f'<h2 class="ph-sr">{esc(d["h1"])}: lista de casas</h2>'
             f'<div class="grid" id="lp-grid" data-ids="{" ".join(h["id"] for h in hs)}"><ul class="ph-lp-list">{lis}</ul></div>\n'
             '</main>\n'
             f'<section class="wrap ph-related" aria-label="Mais buscas"><h2>Condomínios nesta seleção</h2><ul>{conds_lis}</ul>\n'
             f'<h2>Outras buscas</h2><ul class="ph-tags">{tags}<li><a href="/{SB.LP_DIR}/">Todas as buscas</a></li><li><a href="/condominios.html">Todos os condomínios</a></li></ul></section>\n')
    return (head(d["title"], desc, url, og, "website", ld, "\n", d["h1"], robots="index, follow, max-image-preview:large" if d["indexar"] else "noindex, follow")
            + f"{SCRIPTS}\n{corpo}{LP_JS}\n</body></html>\n")

def hub_page(ctx):
    url = f"{BASE}/{SB.LP_DIR}/"
    title = "Buscar casas em condomínio por cidade, região e preço | Prime House"
    desc = "Encontre casas à venda em condomínios fechados de Belém, Ananindeua e Marituba por cidade, região, características e faixa de preço."
    grupos = [("cidade", "Por cidade"), ("regiao", "Por região"), ("caracteristica", "Por característica"), ("preco", "Por faixa de preço")]
    trilha = [("Início", "/"), ("Buscar casas", f"/{SB.LP_DIR}/")]
    lista = {"@type": "ItemList", "numberOfItems": len(ctx["lps"]),
             "itemListElement": [{"@type": "ListItem", "position": i + 1, "url": BASE + d["url"], "name": d["h1"]} for i, d in enumerate(ctx["lps"])]}
    ld = grafo({"@type": "CollectionPage", "@id": url, "url": url, "name": title.replace(" | Prime House", ""), "description": desc,
                "inLanguage": "pt-BR", "isPartOf": {"@type": "WebSite", "@id": BASE + "/#site"}, "mainEntity": lista}, SB.crumbs_ld(BASE, trilha))
    cols = ""
    for g, nome in grupos:
        ds = [d for d in ctx["lps"] if d["grupo"] == g]
        if ds:
            cols += (f'<div><h2 class="ph-hub-h">{nome}</h2><ul class="ph-lp-list">'
                     + "".join(f'<li><a href="{d["url"]}">{esc(d["h1"])} · {SB.plural(len(d["casas"]), "casa", "casas")}</a></li>' for d in ds) + "</ul></div>")
    corpo = (f'<main class="section wrap ph-lp">{SB.crumbs_html(trilha)}\n'
             '<div class="section-head"><div><div class="eyebrow">BUSCAR CASAS</div><h1>Casas em condomínio por cidade, região e preço</h1>\n'
             '<div class="lp-intro"><p>Escolha por onde começar: a cidade, a região, o que a casa precisa ter ou a faixa de preço. Todas as casas estão em condomínios fechados de Belém, Ananindeua e Marituba.</p></div></div></div>\n'
             f'<div class="ph-hub-grid">{cols}<div><h2 class="ph-hub-h">Por condomínio</h2><ul class="ph-lp-list"><li><a href="/condominios.html">Todos os condomínios</a></li></ul></div></div>\n'
             '</main>\n')
    pg = head(title, desc, url, f"{BASE}/img/og-prime-house.jpg", "website", ld, "\n", "Prime House") + f"{SCRIPTS}\n{corpo}</body></html>\n"
    return pg, title, desc

def pagina_404(ctx):
    links = "".join(f'<li><a href="{d["url"]}">{esc(d["h1"])}</a></li>' for d in ctx["lps"] if d["grupo"] in ("cidade", "regiao"))
    js = ("<script>(()=>{const m=location.pathname.match(/^\\/casa\\/([^/]+)/);if(!m||typeof CASAS==='undefined')return;"
          "const id=decodeURIComponent(m[1]).replace(/\\.html$/,'');if(CASAS.some(c=>c.id===id))location.replace('/casa/'+id+'/');})();</script>")
    return ('<!doctype html><html lang="pt-BR"><head>\n<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">\n'
            '<title>Página não encontrada | Prime House</title>\n<meta name="robots" content="noindex">\n<base href="/">\n'
            f'{HEAD_COMUM}\n<link rel="stylesheet" href="style.css">\n</head><body>\n{SCRIPTS}\n'
            '<main class="section wrap ph-lp"><div class="section-head"><div><div class="eyebrow">PÁGINA NÃO ENCONTRADA</div><h1>Esta página não existe mais</h1>\n'
            '<div class="lp-intro"><p>A casa ou o endereço que você abriu pode ter mudado. Veja as casas à venda nos links abaixo ou fale com o corretor pelo WhatsApp (91) 98010-1026.</p></div></div></div>\n'
            f'<ul class="ph-lp-list"><li><a href="/">Todas as casas</a></li><li><a href="/{SB.LP_DIR}/">Buscar por cidade, região e preço</a></li>{links}<li><a href="/condominios.html">Todos os condomínios</a></li></ul>\n'
            f'</main>\n{js}\n</body></html>\n')

# ---------- home ----------
GSC_TAG = '<meta name="google-site-verification" content="sGXqxqmn7jc0vuZthDnsGmqrnFCHw3tOYN5KUzs8oew" />'  # Search Console (não remover)
HOME_TITLE = "Casas em condomínio à venda em Belém e Ananindeua | Prime House"
HOME_DESC = "Casas à venda em condomínios fechados de Belém, Ananindeua e Marituba, com fotos, preços e mapa. Fale com o corretor da Prime House (CRECI 9493)."
HOME_LD = {"@context": "https://schema.org", "@graph": [
    {"@type": "RealEstateAgent", "@id": BASE + "/#prime-house", "name": "Prime House", "url": BASE + "/",
     "image": BASE + "/img/og-prime-house.jpg", "logo": BASE + "/favicon-192.png",
     "telephone": "+55 91 98010-1026",
     "description": "Casas à venda em condomínios fechados de Belém, Ananindeua e Marituba.",
     "address": {"@type": "PostalAddress", "addressLocality": "Ananindeua", "addressRegion": "PA", "addressCountry": "BR"},
     "areaServed": [{"@type": "City", "name": n} for n in ("Belém", "Ananindeua", "Marituba")],
     "contactPoint": {"@type": "ContactPoint", "telephone": "+55 91 98010-1026", "contactType": "sales", "availableLanguage": "pt-BR"},
     "identifier": {"@type": "PropertyValue", "propertyID": "CRECI", "value": "9493"}},
    {"@type": "WebSite", "@id": BASE + "/#site", "url": BASE + "/", "name": "Prime House", "inLanguage": "pt-BR", "publisher": {"@id": BASE + "/#prime-house"}},
]}
SAME_AS = ["https://share.google/WaO8HK9VfRpjhgesi"]  # URL pública do Perfil da Empresa no Google (maps.app.goo.gl/... ou g.page/...) quando disponível
if SAME_AS:
    HOME_LD["@graph"][0]["sameAs"] = SAME_AS

def atualiza_home(casas, conds, lps=()):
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
    # seção visível "Buscar por região" (links para as páginas de busca)
    grupos = [("cidade", "Por cidade"), ("regiao", "Por região"), ("caracteristica", "Por característica"), ("preco", "Por faixa de preço")]
    cols = "".join(f'<div><h3>{n}</h3><ul class="ph-lp-list">' + "".join(f'<li><a href="{d["url"]}">{esc(d["h1"])}</a></li>' for d in lps if d["grupo"] == g) + "</ul></div>"
                   for g, n in grupos if any(d["grupo"] == g for d in lps))
    secao = (f'<!--ph-lp-home--><section class="section wrap" id="buscar-regiao"><div class="section-head"><div><div class="eyebrow">BUSCAR POR REGIÃO</div>'
             f'<h2>Casas por cidade, região e preço.</h2><p>Atalhos para as buscas mais comuns em Belém, Ananindeua e Marituba.</p></div>'
             f'<a class="text-link" href="/{SB.LP_DIR}/">Ver todas as buscas</a></div><div class="ph-hub-grid">{cols}</div></section><!--/ph-lp-home-->')
    if "<!--ph-lp-home-->" in s:
        s = re.sub(r"<!--ph-lp-home-->.*?<!--/ph-lp-home-->", lambda m: secao, s, flags=re.S)
    elif lps:
        s = s.replace('<div class="condos" id="condos"></div></section>', '<div class="condos" id="condos"></div></section>\n' + secao, 1)
    s = garante_thumbs_js(s)
    p.write_text(s, encoding="utf-8")

def garante_thumbs_js(s):
    if 'src="thumbs.js"' not in s:
        s = s.replace('<script src="site.js"></script>', '<script src="thumbs.js"></script><script src="site.js"></script>', 1)
    return s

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
    # contexto compartilhado: miniaturas, páginas de busca e links internos
    dims = SB.gerar_thumbs(ROOT, casas, conds)
    lps, cond_of = SB.definicoes(casas, conds)
    ncasas = {cd["id"]: sum(1 for h in casas if h["cond"] in (cd.get("casas") or [])) for cd in conds}
    ctx = {"casas": casas, "conds": conds, "lps": lps, "cond_of": cond_of, "dims": dims, "ncasas": ncasas,
           "lp_by_slug": {d["slug"]: d for d in lps}}
    urls = []
    for c in casas:
        pg = casa_page(c, titulos[c["id"]], descs[c["id"]], ctx)
        d = ROOT / "casa" / c["id"]; d.mkdir(parents=True, exist_ok=True)
        (d / "index.html").write_text(pg, encoding="utf-8")
        h = hashlib.sha1((TEMPLATE_V + json.dumps(c, sort_keys=True, ensure_ascii=False)).encode()).hexdigest()[:12]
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
        (d / "index.html").write_text(condo_page(cd, hs, title, desc, ctx), encoding="utf-8")
        h = hashlib.sha1(json.dumps([TEMPLATE_V, cd.get("resumo"), cd.get("nome"), [x["id"] for x in hs]], ensure_ascii=False).encode()).hexdigest()[:12]
        e = estado.get("condominio/" + cd["id"])
        if not e:
            e = {"h": h, "d": git_data(f"condominio/{cd['id']}/index.html")}
        elif e["h"] != h:
            e = {"h": h, "d": HOJE}
        estado["condominio/" + cd["id"]] = e
        urls.append((f"/condominio/{cd['id']}/", e["d"], "0.6"))
    # páginas de busca (cidade, região, característica, preço) + índice
    lp_dir = ROOT / SB.LP_DIR
    validos = {d["slug"] for d in lps}
    if lp_dir.exists():
        for x in lp_dir.iterdir():   # remove páginas de busca que deixaram de ter casas suficientes
            if x.is_dir() and x.name not in validos:
                for f in x.iterdir(): f.unlink()
                x.rmdir()
    lp_urls = []
    for d in lps:
        pg = lp_page(d, ctx)
        dd = lp_dir / d["slug"]; dd.mkdir(parents=True, exist_ok=True)
        (dd / "index.html").write_text(pg, encoding="utf-8")
        h = hashlib.sha1(json.dumps([TEMPLATE_V, d["title"], d["desc_final"], [x["id"] for x in d["casas"]], [x["valor"] for x in d["casas"]]], ensure_ascii=False).encode()).hexdigest()[:12]
        e = estado.get("lp/" + d["slug"])
        if not e or e["h"] != h:
            e = {"h": h, "d": HOJE}
        estado["lp/" + d["slug"]] = e
        if d["indexar"]:
            lp_urls.append((d["url"], e["d"], "0.8" if d["grupo"] in ("cidade", "regiao") else "0.7"))
    for k in list(estado):
        if k.startswith("lp/") and k[3:] not in validos:
            del estado[k]
    pg, _, _ = hub_page(ctx)
    lp_dir.mkdir(exist_ok=True)
    (lp_dir / "index.html").write_text(pg, encoding="utf-8")
    hub_d = max([u[1] for u in lp_urls] or [HOJE])
    urls = [(f"/{SB.LP_DIR}/", hub_d, "0.8")] + lp_urls + urls
    (ROOT / "404.html").write_text(pagina_404(ctx), encoding="utf-8")
    for f in ("casa.html", "condominio.html", "condominios.html"):
        fp = ROOT / f
        t = fp.read_text(encoding="utf-8"); t2 = garante_thumbs_js(t)
        if t2 != t: fp.write_text(t2, encoding="utf-8")
    atualiza_home(casas, conds, lps)
    # condominios.html: lista de condomínios em JSON-LD (ItemList + trilha)
    fp = ROOT / "condominios.html"; t = fp.read_text(encoding="utf-8")
    cu = BASE + "/condominios.html"
    cl = [cd for cd in conds if ncasas.get(cd["id"])] + [cd for cd in conds if not ncasas.get(cd["id"])]
    ldc = grafo({"@type": "CollectionPage", "@id": cu, "url": cu, "name": "Condomínios fechados em Belém, Ananindeua e Marituba", "inLanguage": "pt-BR",
                 "isPartOf": {"@type": "WebSite", "@id": BASE + "/#site"},
                 "mainEntity": {"@type": "ItemList", "numberOfItems": len(cl), "itemListElement": [
                     {"@type": "ListItem", "position": i + 1, "url": f"{BASE}/condominio/{cd['id']}/", "name": cd["nome"]} for i, cd in enumerate(cl)]}},
                SB.crumbs_ld(BASE, [("Início", "/"), ("Condomínios", "/condominios.html")]))
    t = re.sub(r'<script type="application/ld\+json">.*?</script>', lambda m: f'<script type="application/ld+json">{json.dumps(ldc, ensure_ascii=False)}</script>', t, count=1, flags=re.S)
    fp.write_text(t, encoding="utf-8")
    print("paginas_busca=" + ", ".join(f"{d['url']}({len(d['casas'])})" for d in lps))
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
    for f in ([ROOT / "index.html", ROOT / "sitemap.xml", ROOT / "404.html", ROOT / "thumbs.js"] + [x for x in (ROOT / "casa").glob("*/index.html") if x.parent.name not in REDIRECTS]
              + list((ROOT / "condominio").glob("*/index.html")) + list((ROOT / SB.LP_DIR).glob("**/index.html"))):
        t = f.read_text(encoding="utf-8").lower()
        # o rodapé e textos de venda já existentes são conferidos aqui também
        for w in PROIBIDAS:
            if w in t:
                ruins.append((str(f.relative_to(ROOT)), w))
    if ruins:
        print("ATENÇÃO termos proibidos:", ruins[:20], len(ruins)); sys.exit(2)

if __name__ == "__main__":
    main()
