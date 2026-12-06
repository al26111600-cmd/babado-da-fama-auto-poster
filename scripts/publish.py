#!/usr/bin/env python3
"""Publica o Reels na Página do Facebook pela API oficial do Meta
(Graph API, endpoint /{page-id}/video_reels) em 3 fases:
  1. start  -> devolve video_id e upload_url
  2. upload -> envia o MP4 (multipart) para o upload_url
  3. finish -> publica com video_state=PUBLISHED + legenda
Depois, consulta o status até o vídeo ficar pronto.
Só posta na Página (page_id do segredo). Nunca em grupos nem no
perfil pessoal — a API de Reels de Página nem permite isso.
"""
import os
import time

import requests

GRAPH = "https://graph.facebook.com/v21.0"


def _creds():
    page_id = os.environ.get("FB_PAGE_ID", "")
    token = os.environ.get("FB_PAGE_ACCESS_TOKEN", "")
    if not page_id or not token:
        raise RuntimeError("segredos FB_PAGE_ID / FB_PAGE_ACCESS_TOKEN ausentes")
    return page_id, token


def _post(url, **kw):
    r = requests.post(url, timeout=120, **kw)
    try:
        data = r.json()
    except Exception:
        data = {"raw": r.text[:500]}
    if r.status_code >= 400 or "error" in data:
        raise RuntimeError(f"Graph API {r.status_code}: {data}")
    return data


def publish_reel(video_path, caption, timeout_s=600):
    page_id, token = _creds()
    size = os.path.getsize(video_path)
    print(f"  publicando {video_path} ({size / 1e6:.1f} MB) na página {page_id}...")
    start = _post(f"{GRAPH}/{page_id}/video_reels",
                  data={"upload_phase": "start", "access_token": token})
    video_id, upload_url = start["video_id"], start["upload_url"]
    print(f"  video_id {video_id}")
    with open(video_path, "rb") as f:
        up = requests.post(
            upload_url,
            headers={"Authorization": f"OAuth {token}"},
            files={"file": (os.path.basename(video_path), f, "video/mp4")},
            data={"offset": "0", "file_size": str(size)},
            timeout=300,
        )
    if up.status_code >= 400:
        raise RuntimeError(f"upload falhou {up.status_code}: {up.text[:500]}")
    print("  upload OK")
    fin = _post(f"{GRAPH}/{page_id}/video_reels",
                data={"upload_phase": "finish", "video_id": video_id,
                      "video_state": "PUBLISHED", "description": caption,
                      "access_token": token})
    print(f"  finish: {fin}")
    # Aguarda o processamento e confirma a publicação.
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        st = requests.get(f"{GRAPH}/{video_id}",
                          params={"fields": "status", "access_token": token},
                          timeout=30).json()
        status = (st.get("status") or {}).get("video_status")
        print(f"  status do vídeo: {status}")
        if status in ("ready", "published"):
            return {"video_id": video_id,
                    "url": f"https://facebook.com/reel/{video_id}"}
        if status == "error":
            raise RuntimeError(f"vídeo com erro no processamento: {st}")
        time.sleep(20)
    print("  aviso: tempo de processamento estourou, mas o finish retornou OK")
    return {"video_id": video_id,
            "url": f"https://facebook.com/reel/{video_id}"}


if __name__ == "__main__":
    import sys
    print(publish_reel(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else ""))
