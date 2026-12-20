"""Render a crisp 1280x720 silent H.264 setup film (brag.mp4 + brag.jpg) from a real run transcript.

Usage: python scripts/render_setup_film.py <transcript.txt> <out.mp4> <out.jpg> [--vtt <out.vtt>]
Reads lines stamped by run.py --transcript ([YYYY-MM-DDTHH:MM:SS] text), redacts the local username,
and streams RGB frames into ffmpeg (libx264, yuv420p, -an, +faststart).
"""
import argparse
import os
import re
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agl.platform import process  # noqa: E402

WIDTH, HEIGHT = 1280, 720
FPS = 10
MAX_ROWS = 28
BG = (13, 17, 23)
BAR = (22, 27, 34)
BORDER = (48, 54, 61)
FG = (230, 237, 243)
DIM = (139, 148, 158)
ACCENT = (88, 166, 255)
GREEN = (63, 185, 80)
YELLOW = (210, 153, 34)
ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
STAMP_RE = re.compile(r"^\[[^\]]+\]\s?(.*)$")


def _load_font(size):
    for candidate in (
        r"C:\Windows\Fonts\consola.ttf",
        r"C:\Windows\Fonts\lucon.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    ):
        if Path(candidate).is_file():
            return ImageFont.truetype(candidate, size)
    return ImageFont.load_default()


def clean_line(raw, username):
    text = ANSI_RE.sub("", raw.rstrip("\r\n"))
    match = STAMP_RE.match(text)
    if match:
        text = match.group(1)
    if username:
        text = re.sub(re.escape(username), "you", text, flags=re.IGNORECASE)
    return text.replace("\t", "    ")


def wrap_line(text, limit=112):
    if not text:
        return [""]
    out = []
    while len(text) > limit:
        out.append(text[:limit])
        text = text[limit:]
    out.append(text)
    return out


def line_color(text):
    low = text.lower()
    if "level clear" in low or "system online" in low or "created" in low or "milk" in low:
        return GREEN
    if text.startswith("PS ") or text.startswith("You >"):
        return ACCENT
    if "step " in low or "homeport setup" in low:
        return YELLOW
    return FG


def draw_frame(lines, font, bar_font, subtitle=""):
    img = Image.new("RGB", (WIDTH, HEIGHT), BG)
    draw = ImageDraw.Draw(img)
    draw.rectangle([0, 0, WIDTH, 40], fill=BAR)
    draw.line([0, 40, WIDTH, 40], fill=BORDER, width=1)
    for idx, color in enumerate(((255, 95, 86), (255, 189, 46), (39, 201, 63))):
        x = 20 + idx * 20
        draw.ellipse([x - 5, 15, x + 5, 25], fill=color)
    draw.text((88, 12), "Windows PowerShell  -  Homeport live first run", font=bar_font, fill=DIM)
    y = 54
    for text in lines[-MAX_ROWS:]:
        draw.text((24, y), text, font=font, fill=line_color(text))
        y += 22
    if subtitle:
        draw.rectangle([0, HEIGHT - 44, WIDTH, HEIGHT], fill=(10, 14, 20))
        draw.line([0, HEIGHT - 44, WIDTH, HEIGHT - 44], fill=BORDER, width=1)
        draw.text((24, HEIGHT - 32), subtitle, font=bar_font, fill=FG)
    return img


def render_segments(segments, out_mp4, out_jpg):
    font = _load_font(17)
    bar_font = _load_font(16)
    cmd = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{WIDTH}x{HEIGHT}", "-r", str(FPS),
        "-i", "-",
        "-c:v", "libx264", "-crf", "26", "-pix_fmt", "yuv420p", "-an", "-movflags", "+faststart",
        str(out_mp4),
    ]
    proc = process.popen(cmd, stdin=process.PIPE)
    assert proc.stdin is not None
    poster_saved = False
    total_frames = 0
    history = []
    for seg_lines, seconds, subtitle in segments:
        for ln in seg_lines:
            history.extend(wrap_line(ln))
        frame_bytes = draw_frame(history, font, bar_font, subtitle=subtitle).tobytes()
        count = max(1, int(round(seconds * FPS)))
        for _ in range(count):
            proc.stdin.write(frame_bytes)
            total_frames += 1
        if not poster_saved and total_frames > 0 and any("You >" in ln or "LEVEL CLEAR" in ln for ln in history):
            draw_frame(history, font, bar_font, subtitle=subtitle).save(out_jpg, quality=88)
            poster_saved = True
    if not poster_saved:
        draw_frame(history, font, bar_font).save(out_jpg, quality=88)
    proc.stdin.close()
    code = proc.wait()
    if code != 0:
        raise SystemExit(f"ffmpeg failed with exit {code}")
    return total_frames / FPS


def write_vtt(cues, path):
    def fmt(sec):
        ms = int(round(sec * 1000))
        h, ms = divmod(ms, 3_600_000)
        m, ms = divmod(ms, 60_000)
        s, ms = divmod(ms, 1000)
        return f"{h:02d}:{m:02d}:{s:02d}.{ms:03d}"

    parts = ["WEBVTT", ""]
    for idx, (start, end, text) in enumerate(cues, 1):
        parts.append(str(idx))
        parts.append(f"{fmt(start)} --> {fmt(end)}")
        parts.append(text)
        parts.append("")
    Path(path).write_text("\n".join(parts), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("transcript")
    ap.add_argument("out_mp4")
    ap.add_argument("out_jpg")
    ap.add_argument("--vtt", default=None)
    args = ap.parse_args()
    username = os.environ.get("USERNAME", "")
    raw_lines = Path(args.transcript).read_text(encoding="utf-8", errors="replace").splitlines()
    lines = [clean_line(ln, username) for ln in raw_lines]
    # Group into pacing chunks so the whole setup fits cleanly under 60 seconds.
    chunk_size = max(1, (len(lines) + 23) // 24)
    segments = []
    for i in range(0, len(lines), chunk_size):
        segments.append((lines[i:i + chunk_size], 2.0, ""))
    dur = render_segments(segments, args.out_mp4, args.out_jpg)
    sys.stdout.write(f"Wrote {args.out_mp4} ({dur:.1f}s) and {args.out_jpg}\n")


if __name__ == "__main__":
    sys.exit(main())
