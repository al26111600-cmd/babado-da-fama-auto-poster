#!/usr/bin/env python3
"""Busca fofoca fresca nos RSS de Portal Léo Dias, G1 e R7.

Como os endereços exatos dos feeds mudam com o tempo, cada fonte tem uma
lista de candidatos: o primeiro que responder com itens válidos vence.
Se nenhum feed direto funcionar, cai para o RSS do Google Notícias
filtrado por cada site (não precisa de chave).
"""
import difflib
import html
import re
import time
from datetime import datetime, timedelta, timezone

import feedparser
import requests

HEADERS = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) BabadoBot/1.0"}

# (fonte, [urls candidatas])
FEEDS = [
    ("Portal Léo Dias", [
        "https://leodias.com/feed/",
        "https://portal.leodias.com/feed/",
        "https://leodias.com/rss/",
    ]),
    ("G1", [
        "https://g1.globo.com/rss/g1/",
        "https://g1.globo.com/rss/g1/pop-arte/",
        "https://g1.globo.com/dynamo/pop-arte/rss2.xml",
    ]),
    ("R7", [
        "https://entretenimento.r7.com/feed/",
        "https://www.r7.com/feed",
        "https://entretenimento.r7.com/rss.xml",
    ]),
]

# Fallback via Google Notícias (RSS público, sem chave).
GOOGLE_NEWS = (
    "https://news.google.com/rss/search?q=site:{domain}"
    "&hl=pt-BR&gl=BR&ceid=BR:pt-419"
)
GOOGLE_DOMAINS = {
    "Portal Léo Dias": "leodias.com",
    "G1": "g1.globo.com",
    "R7": "r7.com",
}


def _clean(text):
    text = html.unescape(re.sub(r"<[^>]+>", " ", text or ""))
    return re.sub(r"\s+", " ", text).strip()


# O fallback do Google Notícias devolve TUDO do domínio (inclusive
# esporte e política). A página é de fofoca: estes assuntos nunca
# viram Reels. A lista é de exclusão — o que não bate aqui passa.
BLOCK_KEYS = [
    # esporte
    "brasileirão", "brasileirao", "libertadores", "copa do", "campeonato",
    "gol ", "gols", "partida", "técnico", "tecnico", "jogador", "seleção",
    "flamengo", "palmeiras", "corinthians", "futebol", "vôlei", "volei",
    "basquete", "tênis", "fórmula 1", "formula 1", "gp ", "corrida",
    # política / economia / hard news
    "eleição", "eleicao", "deputado", "senador", "presidente lula",
    "bolsonaro", "stf", "câmara", "camara", "senado", "congresso",
    "ministério", "ministerio", "governo federal", "prefeitura",
    "prefeito", "ibovespa", "dólar", "dolar", "inflação", "inflacao",
    "selic", "homicídio", "homicidio", "assassinato", "latrocínio",
    "enchente", "terremoto", "guerra",
    # crime comum (não é fofoca de famoso: o assunto vira só
    # manchete policial e a foto livre nunca é da pessoa certa)
    "preso", "prisão", "prisao", "condenado", "condenada", "estupro",
    "estuprar", "matar", "assassin", "tortur", "agress", "violência",
    "violencia", "sequestro", "feminicídio", "feminicidio", "estuprada",
    "espancada", "espancado",
]


def _blocked(titulo):
    low = " " + titulo.lower() + " "
    return any(k in low for k in BLOCK_KEYS)


def _published(entry):
    for key in ("published_parsed", "updated_parsed"):
        val = entry.get(key)
        if val:
            return datetime(*val[:6], tzinfo=timezone.utc)
    return None


def _fetch(url, timeout=20):
    try:
        r = requests.get(url, headers=HEADERS, timeout=timeout)
        r.raise_for_status()
        feed = feedparser.parse(r.content)
        return feed.entries or []
    except Exception as exc:  # noqa: BLE001 - feed quebrado não pode parar a rotina
        print(f"  feed falhou {url}: {exc}")
        return []


def collect(max_age_hours=24):
    """Retorna itens frescos: [{titulo, resumo, url, fonte, publicado}]."""
    cutoff = datetime.now(timezone.utc) - timedelta(hours=max_age_hours)
    items = []
    for fonte, urls in FEEDS:
        entries = []
        for url in urls:
            entries = _fetch(url)
            if entries:
                print(f"  feed OK: {fonte} <- {url} ({len(entries)} itens)")
                break
        if not entries:
            domain = GOOGLE_DOMAINS[fonte]
            entries = _fetch(GOOGLE_NEWS.format(domain=domain))
            if entries:
                print(f"  feed OK (Google Notícias): {fonte} ({len(entries)} itens)")
        for e in entries:
            titulo = _clean(e.get("title"))
            link = (e.get("link") or "").strip()
            resumo = _clean(e.get("summary") or e.get("description"))
            pub = _published(e)
            if not titulo or not link:
                continue
            if _blocked(titulo):
                continue
            if pub and pub < cutoff:
                continue
            items.append({
                "titulo": titulo,
                "resumo": resumo,
                "url": link,
                "fonte": fonte,
                "publicado": (pub or datetime.now(timezone.utc)).isoformat(),
            })
    # Mais recentes primeiro, sem duplicar URL.
    seen, out = set(), []
    for it in sorted(items, key=lambda x: x["publicado"], reverse=True):
        if it["url"] in seen:
            continue
        seen.add(it["url"])
        out.append(it)
    return out


def _norm(text):
    return re.sub(r"[^a-z0-9 ]", "", text.lower())


def already_posted(titulo, url, posted):
    """True se o assunto já foi postado (mesma URL ou título parecido)."""
    nt = _norm(titulo)
    for p in posted:
        if url and p.get("url") == url:
            return True
        pt = _norm(p.get("titulo", ""))
        if pt and nt and difflib.SequenceMatcher(None, nt, pt).ratio() > 0.75:
            return True
    return False


def too_similar(a, b):
    """Dois assuntos são 'o mesmo' se os títulos compartilham muitas palavras."""
    wa, wb = set(_norm(a).split()), set(_norm(b).split())
    if not wa or not wb:
        return False
    return len(wa & wb) / max(len(wa), len(wb)) > 0.4


def pick_fresh(posted, want=2, max_age_hours=24):
    """Escolhe até `want` assuntos frescos, diferentes entre si e não postados.
    Ordena por relevância de fofoca (palavras-chave de celebridade) e
    depois por data — o fallback do Google Notícias devolve de tudo, e
    sem isso o assunto mais recente seria qualquer filler."""
    gossip_keys = [
        "cantor", "cantora", "ator", "atriz", "bbb", "fazenda", "casamento",
        "noivado", "gravidez", "grávida", "gravida", "término", "termino",
        "separação", "separacao", "flagra", "beijo", "namoro", "namorado",
        "namorada", "show", "carnaval", "novela", "reality", "influencer",
        "sertanejo", "filho", "filha", "bebê", "bebe", "viúva", "viuva",
        "coração", "coracao", "famoso", "famosa", "celebridade", "casal",
        "noivo", "noiva", "herdeiro",
        "herdeira", "aniversário", "aniversario", "festa", "desfile",
        "rainha", "bateria", "dupla", "ex-",
    ]

    def score(item):
        text = (item["titulo"] + " " + item["resumo"]).lower()
        s = sum(1 for k in gossip_keys if k in text)
        if item["fonte"] == "Portal Léo Dias":
            s += 2
        return min(s, 5)

    items = sorted(collect(max_age_hours=max_age_hours),
                   key=lambda x: (score(x), x["publicado"]), reverse=True)
    picked = []
    for item in items:
        if already_posted(item["titulo"], item["url"], posted):
            continue
        if any(too_similar(item["titulo"], p["titulo"]) for p in picked):
            continue
        picked.append(item)
        if len(picked) >= want:
            break
    return picked


if __name__ == "__main__":
    for it in collect():
        print(it["publicado"][:16], "|", it["fonte"], "|", it["titulo"][:90])
