#!/usr/bin/env python3
"""Render mono/specimen.png from the built fonts (RAQM for OpenType features)."""
import os
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST = os.path.join(ROOT, "mono", "dist")

def font(name, size):
    return ImageFont.truetype(os.path.join(DIST, name), size,
                              layout_engine=ImageFont.Layout.RAQM)

W, H = 1500, 3100
img = Image.new("RGB", (W, H), "white")
d = ImageDraw.Draw(img)
x, y = 60, 40

def line(text, fnt, dy, features=None):
    global y
    d.text((x, y), text, font=fnt, fill="black", features=features)
    y += dy

line("Inter Mono", font("InterMono-Bold.ttf", 72), 110)
line("ABCDEFGHIJKLMNOPQRSTUVWXYZ", font("InterMono-Regular.ttf", 52), 78)
line("abcdefghijklmnopqrstuvwxyz", font("InterMono-Regular.ttf", 52), 78)
line("0123456789  Il1|  O0o  mW@%", font("InterMono-Regular.ttf", 52), 78)
line("iiii WWWW mmmm .... 0000", font("InterMono-Regular.ttf", 52), 84)
line("The quick brown fox jumps", font("InterMono-Italic.ttf", 52), 78)
line("over the lazy dog. 1234567890", font("InterMono-Bold.ttf", 52), 78)
line('fn main() { println!("{}", 42); }', font("InterMono-Regular.ttf", 44), 96)
line("fit fjord tiff raft cliff", font("InterMono-Regular.ttf", 52), 96)

line("Slashed seven / zero variants", font("InterMono-Bold.ttf", 44), 76)
rows = [
    ("Mono default     ", "InterMono-Regular.ttf", None),
    ("Mono cv17        ", "InterMono-Regular.ttf", ["cv17"]),
    ("Mono zero visible", "InterMono-Regular.ttf", ["zero"]),
    ("Mono cv18 invis. ", "InterMono-Regular.ttf", ["cv18"]),
    ("Mono cv19 plain  ", "InterMono-Regular.ttf", ["cv19"]),
    ("Mono cv17+cv18   ", "InterMono-Regular.ttf", ["cv17", "cv18"]),
    ("Inter default    ", "Inter-Regular.ttf", None),
    ("Inter cv17       ", "Inter-Regular.ttf", ["cv17"]),
    ("Inter zero visible", "Inter-Regular.ttf", ["zero"]),
    ("Inter cv18 invis.", "Inter-Regular.ttf", ["cv18"]),
]
for label, fname, feats in rows:
    d.text((x, y), label, font=font("InterMono-Regular.ttf", 40), fill="black")
    d.text((x + 640, y), "7 0", font=font(fname, 56), fill="black", features=feats)
    y += 68

line("Zero: visible slash vs invisible (same slash, negative space)",
     font("InterMono-Bold.ttf", 36), 60)
for i, (label, fname, feats) in enumerate([
        ("Inter visible", "Inter-Regular.ttf", ["zero"]),
        ("Inter invis.", "Inter-Regular.ttf", ["cv18"]),
        ("Mono visible", "InterMono-Regular.ttf", ["zero"]),
        ("Mono invis.", "InterMono-Regular.ttf", ["cv18"])]):
    d.text((x + i*360, y), "0", font=font(fname, 200), fill="black",
           features=feats)
    d.text((x + i*360, y + 245), label,
           font=font("InterMono-Regular.ttf", 32), fill="black")
y += 320

line("Box drawing / blocks / braille", font("InterMono-Bold.ttf", 44), 76)
for row in [
    "┌────────┬────────┐  ╔════════╦════════╗  ╭────────╮",
    "│ Inter  │  Mono  │  ║ box    ║ tiling ║  │ arcs   │",
    "├────────┼────────┤  ╠════════╬════════╣  ├────────┤",
    "│        │        │  ║        ║        ║  │        │",
    "└────────┴────────┘  ╚════════╩════════╝  ╰────────╯",
    "┏━━━━━━━━━━━━━━━━┳━━━━━━━━━━━━━━━━┳━━━━━━━━━━━━━━━━┓",
    "┃ heavy          ┃ box            ┃ tiling         ┃",
    "┣━━━━━━━━━━━━━━━━╋━━━━━━━━━━━━━━━━╋━━━━━━━━━━━━━━━━┫",
    "┃                ┃                ┃                ┃",
    "┗━━━━━━━━━━━━━━━━┻━━━━━━━━━━━━━━━━┻━━━━━━━━━━━━━━━━┛",
    "▁▂▃▄▅▆▇█ █▉▊▋▌▍▎▏ ░▒▓█ ▖▗▘▝▚▞ ▀▄▌▐",
    "⠁⠂⠄⡀⢀⠠⠐⠈ ⠿⣿ ⠓⠑⠇⠇⠕ ⠺⠕⠗⠇⠙",
    "←↑→↓↔↕↖↗↘↙ ±×÷≠≤≥∞√∑∏∫∂∆ ●○■□▲△▶▷★☆♥✓✗",
    "🬀🬂🬃🬄🬅🬆🬇🬈🬉🬊🬋🬌🬍🬎🬏 🭀🭁🭂🭃🭄🭅🭆🭇",
    "🬐🬑🬒🬓🬔🬕🬖🬗🬘🬙🬚🬛🬜🬝🬞🬟 🯰🯱🯲🯳🯴🯵🯶🯷🯸🯹",
]:
    # box rows at 48px pitch (line height is 48.398px at 40px font;
    # fractional pitch leaves 1px seams on verticals when rounded)
    if row[0] in "┌│├└┏┃┣┗":
        assert len(row) == 52, (len(row), row)
    line(row, font("InterMono-Regular.ttf", 40),
         48 if row[0] in "┌│├└┏┃┣┗" else 62)

img.save(os.path.join(ROOT, "mono", "specimen.png"))
print("wrote specimen.png", img.size)
img.crop((0, 0, 1500, 820)).save(os.path.join(ROOT, "mono", "specimen-letters-zoom.png"))
zoom = Image.new("RGB", (1500, 760), "white")
zd = ImageDraw.Draw(zoom)
for i, name in enumerate(["InterMono-Regular.ttf", "InterMono-Bold.ttf",
                          "InterMono-Italic.ttf"]):
    zd.text((40, 10 + i * 250), "@ @% mW t f j",
            font=font(name, 240), fill="black")
zoom.save(os.path.join(ROOT, "mono", "specimen-at-zoom.png"))
