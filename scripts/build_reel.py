#!/usr/bin/env python3
"""Monta o Reels 1080x1920 (~30s) — porte do build.sh da rotina manual:
6 segmentos de 5s alternando 3 fotos (zoom in/out), manchetes grandes
em 3 blocos de 10s, selo BABADO DA FAMA no topo e fonte no rodapé.

Lição registrada no controle-diario.json: a largura real da
DejaVuSans-Bold em caixa alta é ~0,78×fontsize por caractere — por isso
aqui o tamanho da fonte é calculado com medição real (PIL) para cada
linha caber em 1000 px; linhas longas demais são divididas.
"""
import os
import subprocess

from PIL import ImageFont

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT2 = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
W, H = 1080, 1920
MAX_W = 1000


def _measure(text, size):
    return ImageFont.truetype(FONT, size).getlength(text)


def fit_size(text, start=80, minimum=46):
    """Maior fonte em que a linha cabe em MAX_W px."""
    size = start
    while size > minimum and _measure(text, size) > MAX_W:
        size -= 2
    return size


def split_line(text, max_chars=14):
    """Divide uma manchete em 2 linhas curtas e equilibradas."""
    words = text.split()
    if len(text) <= max_chars:
        return [text]
    best, best_diff = None, 10 ** 9
    for i in range(1, len(words)):
        a, b = " ".join(words[:i]), " ".join(words[i:])
        diff = abs(len(a) - len(b))
        if max(len(a), len(b)) <= 18 and diff < best_diff:
            best, best_diff = (a, b), diff
    if best:
        return list(best)
    return [" ".join(words[: len(words) // 2]), " ".join(words[len(words) // 2:])]


def headlines_from_text(text):
    """Divide a narração em 3 blocos (~10s cada) e tira de cada bloco uma
    manchete curta (até 2 linhas). Retorna [(l1, l2), ...] x3."""
    words = text.split()
    n = len(words)
    chunks = [words[: n // 3], words[n // 3: 2 * n // 3], words[2 * n // 3:]]
    blocks = []
    for ch in chunks:
        head = " ".join(ch[:6]).upper()
        head = "".join(c for c in head if c.isalnum() or c in " $%!?.")
        lines = split_line(head)
        blocks.append((lines[0], lines[1] if len(lines) > 1 else ""))
    return blocks


def _esc(text):
    return (text.replace("\\", "\\\\").replace("'", "\\'")
                .replace(":", "\\:").replace("%", "\\%"))


def _run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"ffmpeg falhou: {cmd[0]} {r.stderr[-800:]}")
    return r


def mkseg(img, out, zoom_in):
    expr = "1.0+0.0015*on" if zoom_in else "1.12-0.0015*on"
    _run(["ffmpeg", "-y", "-v", "error", "-framerate", "30", "-loop", "1",
          "-t", "5", "-i", img, "-filter_complex",
          f"[0:v]scale=1620:2880:force_original_aspect_ratio=increase,"
          f"crop=1620:2880,zoompan=z='{expr}':x='iw/2-(iw/zoom/2)':"
          f"y='ih/2-(ih/zoom/2)':d=1:s=1080x1920:fps=30,setsar=1,"
          f"format=yuv420p[v]",
          "-map", "[v]", "-c:v", "libx264", "-preset", "medium",
          "-crf", "20", "-pix_fmt", "yuv420p", out])


def build_reel(photos, audio, blocks, source, out, workdir):
    """photos: 3 caminhos; blocks: 3 tuplas (linha1, linha2); source: texto
    da fonte, ex. 'Portal Léo Dias'."""
    segs = []
    for i in range(6):
        seg = os.path.join(workdir, f"seg{i + 1}.mp4")
        mkseg(photos[i % len(photos)], seg, zoom_in=(i % 2 == 0))
        segs.append(seg)
    concat = os.path.join(workdir, "concat.txt")
    with open(concat, "w") as f:
        f.writelines(f"file '{s}'\n" for s in segs)

    # Manchetes com fonte auto-ajustada.
    dt = []
    for bi, (l1, l2) in enumerate(blocks):
        t0, t1 = bi * 10, (bi + 1) * 10
        fs1, fs2 = fit_size(l1), fit_size(l2) if l2 else 80
        dt.append(f"drawtext=fontfile={FONT}:text='{_esc(l1)}':fontcolor=white:"
                  f"fontsize={fs1}:borderw=4:bordercolor=black:"
                  f"x=(w-text_w)/2:y=150:enable='between(t,{t0},{t1})'")
        if l2:
            dt.append(f"drawtext=fontfile={FONT}:text='{_esc(l2)}':"
                      f"fontcolor=#ff007f:fontsize={fs2}:borderw=4:bordercolor=black:"
                      f"x=(w-text_w)/2:y=260:enable='between(t,{t0},{t1})'")
    filters = (
        "[0:v]drawbox=x=0:y=0:w=1080:h=110:color=#ff007f@1:t=fill,"
        "drawbox=x=0:y=1810:w=1080:h=110:color=black@0.85:t=fill,"
        f"drawtext=fontfile={FONT}:text='BABADO DA FAMA':fontcolor=white:"
        f"fontsize=52:x=(w-text_w)/2:y=28,"
        + ",".join(dt) +
        f",drawtext=fontfile={FONT2}:text='Fonte\\: {_esc(source)}':"
        f"fontcolor=white:fontsize=36:x=(w-text_w)/2:y=1845[v];"
        "[1:a]loudnorm=I=-16:TP=-1.5:LRA=11,apad=whole_dur=30,atrim=0:30[a]"
    )
    _run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0",
          "-i", concat, "-i", audio, "-filter_complex", filters,
          "-map", "[v]", "-map", "[a]", "-t", "30", "-r", "30",
          "-c:v", "libx264", "-preset", "medium", "-crf", "20",
          "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
          "-movflags", "+faststart", out])
    # Frames de conferência (t=2, 12, 22), como na rotina manual.
    for t in (2, 12, 22):
        _run(["ffmpeg", "-y", "-v", "error", "-ss", str(t), "-i", out,
              "-vframes", "1", os.path.join(workdir, f"frame{t}s.jpg")])
    info = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration,size",
         "-show_entries", "stream=width,height,codec_name",
         "-of", "default=noprint_wrappers=1", out],
        capture_output=True, text=True, check=True).stdout
    print(f"  reels pronto: {out}\n{info.strip()}")
    return out


if __name__ == "__main__":
    import sys
    photos = sys.argv[1:4]
    print(headlines_from_text(" ".join(sys.argv[4:])))
