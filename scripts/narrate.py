#!/usr/bin/env python3
"""Narração em português — mesma voz da rotina manual.

Primário: Kokoro ONNX local (voz `pf_dora`, pt-BR, speed 1.05), o mesmo
TTS da rotina manual. O modelo (~120 MB) é baixado uma vez e guardado
em cache no workflow (actions/cache); sem o modelo, cai para o
fallback.
Fallback: edge-tts (voz `pt-BR-FranciscaNeural`, gratuita, sem chave
de API) — usado só se o Kokoro falhar.

Variáveis de ambiente:
  KOKORO_MODEL  caminho do kokoro-v1.0.onnx (padrão ~/.cache/kokoro/)
  KOKORO_VOICES caminho do voices-v1.0.bin
  TTS_VOICE     voz do edge-tts no fallback (padrão pt-BR-FranciscaNeural)
"""
import asyncio
import os
import subprocess

MODEL = os.path.expanduser(os.environ.get(
    "KOKORO_MODEL", "~/.cache/kokoro/kokoro-v1.0.onnx"))
VOICES = os.path.expanduser(os.environ.get(
    "KOKORO_VOICES", "~/.cache/kokoro/voices-v1.0.bin"))


def _duration(path):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", path], capture_output=True, text=True, check=True
    ).stdout.strip()
    return float(out)


def _kokoro(text, out):
    import numpy as np
    import soundfile as sf
    from kokoro_onnx import Kokoro
    k = Kokoro(MODEL, VOICES)
    audio, sr = k.create(text, voice="pf_dora", speed=1.05, lang="pt-br")
    idx = np.where(np.abs(audio) > 0.01)[0]
    audio = audio[max(idx[0] - 600, 0): idx[-1] + 1200]
    sf.write(out, audio, sr)


def _edge_tts(text, out):
    import edge_tts
    voice = os.environ.get("TTS_VOICE", "pt-BR-FranciscaNeural")
    asyncio.run(edge_tts.Communicate(
        text, voice, rate="+8%").save(out))


def narrate(text, out):
    try:
        _kokoro(text, out)
        engine = "kokoro/pf_dora"
    except Exception as exc:  # noqa: BLE001 - fallback documentado
        print(f"  kokoro falhou ({exc}); usando edge-tts")
        _edge_tts(text, out)
        engine = "edge-tts"
    if not os.path.exists(out) or os.path.getsize(out) < 1000:
        raise RuntimeError("nenhum TTS gerou áudio")
    dur = _duration(out)
    print(f"  narração: {out} ({dur:.1f}s, {engine})")
    return dur


if __name__ == "__main__":
    import sys
    narrate(sys.argv[1], sys.argv[2])
