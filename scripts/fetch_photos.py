#!/usr/bin/env python3
"""Fotos livres e ATUAIS da pessoa citada — Wikimedia Commons primeiro,
Openverse como reserva. Nunca copia foto de site de fofoca e nunca usa
imagem gerada por IA.

Regras herdadas da rotina manual:
- buscar sempre a foto livre MAIS RECENTE (de preferência 2024-2026);
- 3 fotos diferentes da mesma pessoa para o Reels;
- se não existir foto livre recente, usar a mais recente que existir e
  avisar no log; se não existir nenhuma, o assunto é descartado.
"""
import os
import re
import unicodedata

import requests
from PIL import Image

HEADERS = {"User-Agent": "BabadoBot/1.0 (contato: pagina Babado da Fama)"}
COMMONS = "https://commons.wikimedia.org/w/api.php"
OPENVERSE = "https://api.openverse.org/v1/images/"


def person_from_title(titulo):
    """Primeiro nome próprio plausível do título."""
    cands = person_candidates(titulo)
    return cands[0] if cands else ""


# Palavras que nunca fazem parte de nome próprio num título de fofoca.
_STOP = {
    "indiciada", "indiciado", "indiciados", "confirma", "confirmado",
    "confirmada", "mostra", "revela", "abre", "fala", "conta", "diz",
    "anuncia", "flagrado", "flagrada", "flagrados", "após", "contra",
    "sobre", "para", "pelo", "pela", "antes", "depois", "quando",
    "onde", "novo", "nova", "grande", "brasil", "mostra", "faz",
    "vai", "vem", "sai", "diz", "abre", "morre", "nasce", "casa",
    "termina", "volta", "revela", "detalhe", "exclusivo", "urgente",
    "veja", "fotos", "vídeo", "video",
}


# Palavras capitalizadas que aparecem no início do título mas não são
# nome de famoso — não valem como candidato de 1 palavra só.
_COMMON_SINGLE = {
    "casal", "pai", "mae", "homem", "mulher", "filho", "filha", "ator",
    "atriz", "cantor", "cantora", "quem", "apos", "quando", "onde",
    "como", "dia", "noite", "show", "video", "fotos", "ex", "brasil",
    "famoso", "famosa", "reality", "novela", "carnaval", "morre",
    "nasce", "casa", "volta", "termina", "revela", "mostra", "fala",
    "conta", "diz", "abre", "faz", "vai", "vem", "sai", "bbb",
    "fazenda", "justica", "policia", "governo",
}


def person_candidates(titulo):
    """Lista ordenada de nomes próprios plausíveis do título, do mais
    provável ao menos provável. Filtra sequências capitalizadas que
    contêm verbos/palavras comuns (ex.: 'Jessicao indiciada por' não
    é nome de ninguém)."""
    seqs = re.findall(r"[A-ZÀ-Ú][a-zà-ú]+(?:\s+[A-ZÀ-Ú][a-zà-ú]+)+", titulo)
    out = []
    for s in seqs:
        words = s.split()
        if any(w.lower() in _STOP for w in words):
            continue
        if s in out:
            continue
        out.append(s)
    # 2 palavras primeiro (nomes), depois 3 palavras.
    out.sort(key=lambda s: (len(s.split()) != 2, s))
    # Nome de uma palavra só (Gkay, Zendaya, Anitta): último recurso.
    for s in re.findall(r"[A-ZÀ-Ú][a-zà-ú]{2,}", titulo):
        if s.lower() in _STOP or s.lower() in _COMMON_SINGLE:
            continue
        if s not in out:
            out.append(s)
    if out:
        return out
    # Sem nome próprio: 3 primeiras palavras de conteúdo do título.
    content = [w for w in re.findall(r"[A-Za-zÀ-ú]+", titulo)
               if w.lower() not in {"o", "a", "os", "as", "de", "do", "da", "em",
                                     "que", "e", "com", "para", "já", "não", "se"}]
    return [" ".join(content[:3])] if content else []


def _commons_search(query, limit=12):
    params = {
        "action": "query", "format": "json",
        "generator": "search", "gsrsearch": f"{query} filetype:bitmap",
        "gsrnamespace": 6, "gsrlimit": limit,
        "prop": "imageinfo",
        "iiprop": "url|size|timestamp|extmetadata",
        "iiurlwidth": 1600,
    }
    try:
        r = requests.get(COMMONS, params=params, headers=HEADERS, timeout=25)
        r.raise_for_status()
        pages = r.json().get("query", {}).get("pages", {})
    except Exception as exc:  # noqa: BLE001
        print(f"  Commons falhou ({query}): {exc}")
        return []
    out = []
    for p in pages.values():
        info = (p.get("imageinfo") or [{}])[0]
        width = info.get("width") or 0
        if width < 700:  # pequena demais para 1080x1920
            continue
        lic = (info.get("extmetadata", {}).get("LicenseShortName", {}) or {}).get("value", "?")
        out.append({
            "url": info.get("thumburl") or info.get("url"),
            "orig": info.get("url"),
            "title": p.get("title", ""),
            "width": width,
            "timestamp": info.get("timestamp", ""),
            "license": lic,
            "source": "Wikimedia Commons",
        })
    # Mais recentes primeiro.
    return sorted(out, key=lambda x: x["timestamp"], reverse=True)


def _openverse_search(query, limit=8):
    try:
        r = requests.get(OPENVERSE, params={"q": query, "license_type": "all",
                                             "page_size": limit, "filter_dead": "false"},
                         headers=HEADERS, timeout=25)
        r.raise_for_status()
        results = r.json().get("results", [])
    except Exception as exc:  # noqa: BLE001
        print(f"  Openverse falhou ({query}): {exc}")
        return []
    out = []
    for it in results:
        if not it.get("url") or (it.get("width") or 0) < 700:
            continue
        out.append({
            "url": it["url"],
            "orig": it.get("foreign_landing_url", ""),
            "title": it.get("title", ""),
            "width": it.get("width"),
            "timestamp": it.get("created_on", ""),
            "license": it.get("license", "?"),
            "source": "Openverse",
        })
    return out


def _download(url, dest):
    r = requests.get(url, headers=HEADERS, timeout=40)
    r.raise_for_status()
    with open(dest, "wb") as f:
        f.write(r.content)
    im = Image.open(dest)
    im.verify()
    return dest


def _flat(text):
    """Minúsculas sem acento, para comparar nome com título do arquivo."""
    text = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode()
    return text.lower()


def _name_in_title(query, title):
    words = [w for w in _flat(query).split() if len(w) >= 4]
    flat_title = _flat(title)
    return any(w in flat_title for w in words)


def search_photos(query, workdir, count=3):
    """Baixa até `count` fotos livres diferentes. Retorna a lista de
    dicts {path, title, source, license, timestamp}.
    Exige que pelo menos 1 das fotos tenha o nome da pessoa no título
    do arquivo — sem isso o Commons devolve qualquer coisa (ex.: foto
    de shopping para uma busca sem nome próprio)."""
    os.makedirs(workdir, exist_ok=True)
    candidates = _commons_search(query) or _openverse_search(query)
    if not candidates:
        candidates = _openverse_search(query)
    # Quem tem o nome no título primeiro; dentro de cada grupo,
    # as mais recentes primeiro (ordenação estável em 2 passos).
    candidates.sort(key=lambda c: c["timestamp"], reverse=True)
    candidates.sort(key=lambda c: not _name_in_title(query, c["title"]))
    picked, seen_urls = [], set()
    for i, c in enumerate(candidates):
        if len(picked) >= count:
            break
        if c["url"] in seen_urls:
            continue
        seen_urls.add(c["url"])
        ext = ".jpg" if ".png" not in c["url"].lower() else ".png"
        dest = os.path.join(workdir, f"foto{i + 1}{ext}")
        try:
            _download(c["url"], dest)
            # Fotos gigantes deixam o zoompan lento: teto de 1800 px.
            im = Image.open(dest)
            if im.width > 1800:
                im.thumbnail((1800, 1800))
                im.save(dest)
            picked.append({**c, "path": dest})
            print(f"  foto: {c['title'][:70]} ({c['timestamp'][:10]}, "
                  f"{c['license']}, {c['source']})")
        except Exception as exc:  # noqa: BLE001
            print(f"  foto descartada {c['url'][:60]}: {exc}")
    if picked and not any(_name_in_title(query, p["title"]) for p in picked):
        print(f"  SEM FOTO DA PESSOA para '{query}' — assunto descartado")
        for p in picked:
            os.remove(p["path"])
        return []
    if not picked:
        print(f"  SEM FOTO LIVRE para '{query}' — assunto descartado")
    return picked


if __name__ == "__main__":
    import sys
    print(person_from_title(" ".join(sys.argv[1:]) or "Sabrina Sato confirma que o filho nasce em dezembro"))
