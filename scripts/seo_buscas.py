"""Landing pages de busca local (cidade, região, característica e faixa de preço), miniaturas de
imagens, links internos e 404 do site Prime House. Usado por gerar_seo.py; não rodar sozinho."""
import json, re, html, unicodedata, pathlib

esc = lambda s: html.escape(str(s), quote=True)
fold = lambda t: unicodedata.normalize("NFD", str(t or "")).encode("ascii", "ignore").decode().lower()
LP_DIR = "casas-a-venda"
MIN_CASAS = 3          # bairro/região só vira página com pelo menos 3 casas em 2+ condomínios
MIN_CASAS_CARAC = 3    # característica / faixa de preço

# ---------- miniaturas (cards e galerias) ----------
def gerar_thumbs(root, casas, conds, largura=800):
    """Cria <foto>-w800.webp para a capa de cada casa e para as fotos de áreas comuns dos condomínios
    (só se a original for mais larga que 900 px) e grava thumbs.js com o mapa usado pelo site.js."""
    from PIL import Image
    fontes = [c["img"][0] for c in casas if c.get("img")]
    for cd in conds:
        fontes += [f["src"] for f in (cd.get("fotosAreasComuns") or [])]
    mapa, dims = {}, {}
    for src in dict.fromkeys(fontes):
        p = root / src
        if not p.exists():
            continue
        with Image.open(p) as im:
            w, h = im.size
            dims[src] = (w, h)
            if w <= 900:
                continue
            t = p.with_name(p.stem + f"-w{largura}.webp")
            if not t.exists() or t.stat().st_mtime < p.stat().st_mtime:
                im2 = im.convert("RGB").resize((largura, round(h * largura / w)), Image.LANCZOS)
                im2.save(t, "WEBP", quality=78, method=6)
        mapa[src] = [str(t.relative_to(root)), largura, w]
    (root / "thumbs.js").write_text("window.PH_THUMBS=" + json.dumps(mapa, ensure_ascii=False, separators=(",", ":")) + ";\n", encoding="utf-8")
    return dims

# ---------- critérios ----------
def tem_piscina(h):   # mesma regra do filtro "Piscina" do site (piscina da casa, não do condomínio)
    t = fold(h.get("nome")) + " | " + fold(h.get("desc")) + " | " + " | ".join(fold(d) for d in h.get("dif") or [])
    d = fold(h.get("desc"))
    return bool(re.search(r"piscina privativa|piscina com deck", t) or "voltada para a piscina" in d or "gourmet com churrasqueira e piscina" in d)

def terrea(h):
    t = fold(h.get("nome")) + " | " + fold(h.get("desc")) + " | " + " | ".join(fold(d) for d in h.get("dif") or [])
    return bool(re.search(r"\bterrea\b", t))

def definicoes(casas, conds):
    cond_of = {}
    for cd in conds:
        for n in cd.get("casas") or []:
            cond_of[n] = cd
    loc = lambda h: (cond_of.get(h["cond"]) or {}).get("local") or ""
    L = []
    def add(slug, grupo, nome, h1, eyebrow, title, intro, filtro, desc=None):
        L.append(dict(slug=slug, grupo=grupo, nome=nome, h1=h1, eyebrow=eyebrow, title=title, intro=intro, filtro=filtro, desc=desc))
    # cidades
    add("belem", "cidade", "Belém", "Casas em condomínio à venda em Belém", "BELÉM · PA",
        "Casas em condomínio à venda em Belém | Prime House",
        "Casas à venda em condomínios fechados de Belém, da Augusto Montenegro ao Mangueirão e a Icoaraci.",
        lambda h: h["cidade"] == "Belém")
    add("ananindeua", "cidade", "Ananindeua", "Casas em condomínio à venda em Ananindeua", "ANANINDEUA · PA",
        "Casas em condomínio à venda em Ananindeua | Prime House",
        "Casas à venda em condomínios fechados de Ananindeua, no Coqueiro, na BR-316 e no centro da cidade.",
        lambda h: h["cidade"] == "Ananindeua")
    add("marituba", "cidade", "Marituba", "Casas em condomínio à venda em Marituba", "MARITUBA · PA",
        "Casas em condomínio à venda em Marituba | Prime House",
        "Casas à venda em condomínios fechados de Marituba, na região metropolitana de Belém.",
        lambda h: h["cidade"] == "Marituba")
    # regiões / bairros
    add("augusto-montenegro", "regiao", "Augusto Montenegro", "Casas em condomínio na Augusto Montenegro", "BELÉM · AUGUSTO MONTENEGRO",
        "Casas em condomínio na Augusto Montenegro e Parque Verde, Belém | Prime House",
        "A Rodovia Augusto Montenegro reúne muitos dos condomínios de casas de Belém, sobretudo no Parque Verde, perto do Parque Shopping.",
        lambda h: loc(h).startswith("Rod. Augusto Montenegro"))
    add("coqueiro", "regiao", "Coqueiro", "Casas em condomínio no Coqueiro", "COQUEIRO · BELÉM E ANANINDEUA",
        "Casas em condomínio à venda no Coqueiro, Ananindeua e Belém | Prime House",
        "O Coqueiro fica entre Belém e Ananindeua, com condomínios na Av. Gov. Hélio Gueiros, na Rod. Mário Covas e no Quarenta Horas.",
        lambda h: "coqueiro" in fold(h.get("bairro")))
    add("br-316", "regiao", "BR-316", "Casas em condomínio na BR-316", "ANANINDEUA · BR-316",
        "Casas em condomínio na BR-316, Ananindeua | Prime House",
        "Condomínios de casas às margens da BR-316 em Ananindeua, nos bairros Atalaia e Águas Brancas, com acesso rápido a Belém e Marituba.",
        lambda h: loc(h).startswith("BR-316"))
    add("mangueirao", "regiao", "Mangueirão", "Casas em condomínio no Mangueirão", "BELÉM · MANGUEIRÃO",
        "Casas em condomínio à venda no Mangueirão, Belém | Prime House",
        "Casas em condomínios fechados no Mangueirão, entre a Av. Centenário e a Av. dos Planetas, em Belém.",
        lambda h: h.get("bairro") == "Mangueirão")
    add("tapana-icoaraci", "regiao", "Tapanã e Icoaraci", "Casas em condomínio no Tapanã e em Icoaraci", "BELÉM · TAPANÃ E ICOARACI",
        "Casas em condomínio à venda no Tapanã e em Icoaraci, Belém | Prime House",
        "Casas em condomínios fechados no Tapanã e em Icoaraci, na parte norte de Belém.",
        lambda h: fold(h.get("bairro")).startswith("tapana") or "icoaraci" in fold(h.get("bairro")))
    # características
    add("com-piscina", "caracteristica", "Casas com piscina", "Casas com piscina em condomínio", "CASA COM PISCINA",
        "Casas com piscina em condomínio à venda em Belém e Ananindeua | Prime House",
        "Casas com piscina privativa, só da casa, em condomínios fechados de Belém e Ananindeua.",
        tem_piscina)
    add("terreas", "caracteristica", "Casas térreas", "Casas térreas em condomínio", "CASA TÉRREA",
        "Casas térreas em condomínio à venda em Belém e região | Prime House",
        "Casas térreas, tudo em um só piso, em condomínios fechados de Belém e região.",
        terrea)
    add("3-suites", "caracteristica", "Casas com 3 suítes", "Casas com 3 suítes em condomínio", "3 SUÍTES",
        "Casas com 3 suítes em condomínio à venda em Belém e Ananindeua | Prime House",
        "Casas com 3 suítes em condomínios fechados de Belém e Ananindeua.",
        lambda h: h.get("s") == 3)
    add("4-suites", "caracteristica", "Casas com 4 suítes ou mais", "Casas com 4 suítes ou mais em condomínio", "4 SUÍTES OU MAIS",
        "Casas com 4 suítes em condomínio à venda em Belém e Ananindeua | Prime House",
        "Casas com 4 suítes ou mais em condomínios fechados de Belém e Ananindeua.",
        lambda h: (h.get("s") or 0) >= 4)
    # faixas de preço
    add("ate-1-milhao", "preco", "Até R$ 1 milhão", "Casas em condomínio até R$ 1 milhão", "ATÉ R$ 1 MILHÃO",
        "Casas em condomínio até R$ 1 milhão em Belém e Ananindeua | Prime House",
        "Casas em condomínios fechados de Belém e região com preço de até R$ 1 milhão.",
        lambda h: h["valor"] <= 1_000_000)
    add("1-a-2-milhoes", "preco", "De R$ 1 a 2 milhões", "Casas em condomínio de R$ 1 a 2 milhões", "DE R$ 1 A 2 MILHÕES",
        "Casas em condomínio de R$ 1 a 2 milhões em Belém e Ananindeua | Prime House",
        "Casas em condomínios fechados de Belém e região com preço entre R$ 1 milhão e R$ 2 milhões.",
        lambda h: 1_000_000 < h["valor"] <= 2_000_000)
    add("acima-de-2-milhoes", "preco", "Acima de R$ 2 milhões", "Casas em condomínio acima de R$ 2 milhões", "ACIMA DE R$ 2 MILHÕES",
        "Casas em condomínio acima de R$ 2 milhões em Belém | Prime House",
        "Casas em condomínios fechados de Belém e região com preço acima de R$ 2 milhões.",
        lambda h: h["valor"] > 2_000_000)
    # monta, descartando páginas finas ou duplicadas
    out, vistos = [], set()
    conj_cond = {frozenset(h["id"] for h in casas if h["cond"] in (cd.get("casas") or [])) for cd in conds}
    for d in L:
        hs = sorted([h for h in casas if d["filtro"](h)], key=lambda x: x["valor"])
        ids = frozenset(h["id"] for h in hs)
        ncond = len({h["cond"] for h in hs})
        if d["grupo"] == "cidade":
            ok = len(hs) >= 1
        elif d["grupo"] == "regiao":
            ok = len(hs) >= MIN_CASAS and ncond >= 2 and ids not in conj_cond
        else:
            ok = len(hs) >= MIN_CASAS_CARAC
        if not ok or ids in vistos:
            continue
        vistos.add(ids)
        d["casas"] = hs
        d["indexar"] = len(hs) >= MIN_CASAS  # cidade com poucas casas: página útil, mas fora do índice e do sitemap
        d["url"] = f"/{LP_DIR}/{d['slug']}/"
        out.append(d)
    return out, cond_of

# ---------- HTML ----------
def crumbs_ld(base, itens):
    return {"@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": i + 1, "name": n, "item": base + u} for i, (n, u) in enumerate(itens)]}

def crumbs_html(itens):
    partes = []
    for i, (n, u) in enumerate(itens):
        partes.append(f'<a href="{u}">{esc(n)}</a>' if i < len(itens) - 1 else f'<span aria-current="page">{esc(n)}</span>')
    return '<nav class="ph-crumbs" aria-label="Você está em">' + ' <span aria-hidden="true">›</span> '.join(partes) + '</nav>'

def casa_li(h, brl, local, brief):
    b = brief(h)
    return (f'<li><a href="/casa/{h["id"]}/">Casa no {esc(h["cond"])}, {esc(local(h))}'
            f'{(" · " + esc(b)) if b else ""} · {brl(h["valor"])}</a></li>')

def plural(n, s, p):
    return f"{n} {s if n == 1 else p}"

def lp_textos(d, brl):
    hs = d["casas"]
    conds = {}
    for h in hs:
        conds[h["cond"]] = conds.get(h["cond"], 0) + 1
    top = sorted(conds.items(), key=lambda x: (-x[1], x[0]))
    nomes = [n for n, _ in top[:3]]
    lista = ", ".join(nomes[:-1]) + (" e " + nomes[-1] if len(nomes) > 1 else nomes[0])
    p1 = d["intro"]
    p2 = (f"Nesta seleção há {plural(len(hs), 'casa', 'casas')} em {plural(len(conds), 'condomínio', 'condomínios')}"
          + (f", como {lista}." if len(conds) > 1 else f": {nomes[0]}.")
          + " Cada casa tem fotos, preço e a localização aproximada do condomínio.")
    p3 = "Quer visitar ou saber mais sobre uma casa? Fale com o corretor pelo WhatsApp (91) 98010-1026."
    desc = d.get("desc") or (d["intro"].rstrip(".") + f". {plural(len(hs), 'opção', 'opções')} com fotos e preço. Fale com o corretor.")
    if len(desc) > 160:
        desc = (f"{d['h1']}: {plural(len(hs), 'casa', 'casas')} com fotos, preço e localização. Fale com o corretor da Prime House.")
    return p1, p2, p3, desc, top

