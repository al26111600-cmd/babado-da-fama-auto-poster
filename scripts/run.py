#!/usr/bin/env python3
"""Orquestrador da rotina Babado da Fama no GitHub Actions.

A cada execução: busca 2 fofocas frescas e diferentes, monta 2 Reels
narrados (1080x1920, ~30s) e publica na Página Babado da Fama.
Sem segredos configurados, roda em modo dry-run: monta os Reels e
não publica (serve para testar o workflow).

Uso:
  python3 scripts/run.py [--dry-run] [--topics N]
"""
import argparse
import json
import os
import re
import sys
import unicodedata

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_reel
import fetch_news
import fetch_photos
import narrate
import publish

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = os.path.join(ROOT, "work")
POSTED = os.path.join(ROOT, "posted.json")
HASHTAGS_BASE = ["#fofoca", "#famosos", "#babado", "#babadodafama"]

QUESTIONS = [
    ("casamento", "Você vai acompanhar? Comenta aí! 👇"),
    ("gravid", "Será que vem aí? Comenta aí! 👇"),
    ("término", "Você já esperava? Comenta aí! 👇"),
    ("termin", "Você já esperava? Comenta aí! 👇"),
    ("separ", "Você já esperava? Comenta aí! 👇"),
    ("flagr", "E você, o que achou? Comenta aí! 👇"),
    ("default", "E você, o que achou? Comenta aí! 👇"),
]


def slug(text):
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    text = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return text[:40] or "babado"


def load_posted():
    try:
        with open(POSTED) as f:
            return json.load(f)
    except FileNotFoundError:
        return []


def save_posted(posted):
    with open(POSTED, "w") as f:
        json.dump(posted, f, ensure_ascii=False, indent=2)


def narration_text(topic):
    """Texto da narração (~75-85 palavras) a partir do título + resumo."""
    titulo = topic["titulo"].strip()
    resumo = topic["resumo"].strip()
    # Frases do resumo, sem a primeira se ela repetir o título.
    frases = [s.strip() for s in re.split(r"(?<=[.!?])\s+", resumo) if s.strip()]
    corpo, n_words = [], len(titulo.split()) + 12
    for s in frases:
        if n_words + len(s.split()) > 88:
            break
        if s.lower().rstrip(".!") in titulo.lower():
            continue
        corpo.append(s)
        n_words += len(s.split())
    text = f"É babado, Brasil! {titulo} Segundo {topic['fonte']}, " + " ".join(corpo)
    if not text.rstrip().endswith(("!", "?", ".")):
        text += "."
    return text + " E aí, o que você achou? Comenta aqui!"


def question_for(titulo):
    low = titulo.lower()
    for key, q in QUESTIONS:
        if key != "default" and key in low:
            return q
    return QUESTIONS[-1][1]


def hashtags_for(topic, person):
    tags = list(HASHTAGS_BASE)
    if person:
        tags.append("#" + slug(person).replace("-", ""))
    for w in ("casamento", "gravidez", "termino", "separacao", "carnaval",
              "bbb", "fazenda", "show", "filme", "serie"):
        if w in topic["titulo"].lower():
            tags.append("#" + w)
    return " ".join(tags[:12])


def caption_for(topic, person):
    titulo = topic["titulo"].strip()
    resumo = topic["resumo"].strip()
    frases = [s.strip() for s in re.split(r"(?<=[.!?])\s+", resumo) if s.strip()]
    curto = " ".join(frases[:2])[:600]
    data = topic["publicado"][:10]
    return (
        f"🚨 {titulo.upper()}!\n\n"
        f"{curto}\n\n"
        f"{question_for(titulo)}\n\n"
        f"Fonte: {topic['fonte']} ({data})\n\n"
        f"{hashtags_for(topic, person)}"
    )


def process_topic(topic, posted, dry_run):
    print(f"\n=== {topic['titulo']} ({topic['fonte']})")
    topic_dir = os.path.join(WORK, slug(topic["titulo"]))
    os.makedirs(topic_dir, exist_ok=True)

    photos, person = [], ""
    for cand in fetch_photos.person_candidates(topic["titulo"])[:3]:
        print(f"  pessoa (tentativa): {cand}")
        photos = fetch_photos.search_photos(cand, topic_dir, count=3)
        if photos:
            person = cand
            break
    if not photos:
        print("  DESCARTADO: sem foto livre")
        return None

    text = narration_text(topic)
    print(f"  narração ({len(text.split())} palavras): {text[:120]}...")
    audio = os.path.join(topic_dir, "narracao.wav")
    narrate.narrate(text, audio)

    blocks = build_reel.headlines_from_text(text)
    out = os.path.join(topic_dir, f"reels-{slug(topic['titulo'])}-30s.mp4")
    build_reel.build_reel([p["path"] for p in photos], audio, blocks,
                          topic["fonte"], out, topic_dir)

    caption = caption_for(topic, person)
    if dry_run:
        print(f"  DRY-RUN: Reels montado em {out}, publicação pulada")
        print(f"  legenda:\n{caption}")
        return None

    result = publish.publish_reel(out, caption)
    print(f"  PUBLICADO: {result['url']}")
    foto_txt = "; ".join(
        f"{p['title']} ({p['timestamp'][:10]}, {p['license']}, {p['source']})"
        for p in photos)
    return {
        "titulo": topic["titulo"],
        "url": result["url"],
        "fonte": f"{topic['fonte']} ({topic['publicado'][:10]})",
        "foto": foto_txt,
        "hora": topic["publicado"][11:16],
        "data": topic["publicado"][:10],
        "tipo": "video",
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--topics", type=int, default=2)
    args = ap.parse_args()

    dry_run = args.dry_run or not (
        os.environ.get("FB_PAGE_ID") and os.environ.get("FB_PAGE_ACCESS_TOKEN"))
    if dry_run:
        print("Modo dry-run (sem segredos ou --dry-run): monta sem publicar.")
    os.makedirs(WORK, exist_ok=True)

    posted = load_posted()
    # Pega mais candidatos que o necessário: um assunto pode ser
    # descartado (sem foto livre), e a execução tenta o próximo.
    candidates = fetch_news.pick_fresh(posted, want=args.topics + 4)
    print(f"{len(candidates)} assunto(s) fresco(s) para esta execução.")
    new_posts = []
    for topic in candidates:
        if len(new_posts) >= args.topics:
            break
        try:
            rec = process_topic(topic, posted, dry_run)
            if rec:
                new_posts.append(rec)
        except Exception as exc:  # noqa: BLE001 - um assunto não pode matar o outro
            print(f"  ERRO no assunto '{topic['titulo'][:60]}': {exc}")
    if new_posts:
        posted.extend(new_posts)
        save_posted(posted)
        print(f"\nOK: {len(new_posts)} Reels publicado(s).")
    else:
        print("\nOK: nenhum Reels publicado nesta execução "
              "(sem notícia nova, sem foto livre ou dry-run).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
