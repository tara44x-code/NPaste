"""Generates the NPASTE icon (assets/icon.png + assets/icon.ico).

Run:  pip install pillow && python tools/make_icon.py
"""

from __future__ import annotations  # Python 3.8 (Windows 7) support
import os

from PIL import Image, ImageChops, ImageDraw, ImageFilter

S = 1024
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "assets")

CYAN = (0, 240, 255)
MAGENTA = (255, 43, 214)


def gradient(c1, c2, horizontal=False):
    g = Image.new("RGB", (S, S))
    d = ImageDraw.Draw(g)
    for i in range(S):
        t = i / (S - 1)
        c = tuple(int(c1[k] * (1 - t) + c2[k] * t) for k in range(3))
        d.line((i, 0, i, S) if horizontal else (0, i, S, i), fill=c)
    return g


def n_shape(draw, width):
    # a slightly slanted "N" drawn as one neon tube, plus the paste caret
    pts = [(300, 760), (360, 270), (650, 750), (710, 260)]
    draw.line(pts, fill=255, width=width, joint="curve")
    for x, y in (pts[0], pts[-1]):
        r = width // 2
        draw.ellipse((x - r, y - r, x + r, y + r), fill=255)
    # caret / cursor under the N
    draw.rounded_rectangle((420, 820, 600, 820 + width), width // 2, fill=255)


def neon():
    color = gradient(CYAN, MAGENTA, horizontal=True)
    out = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    for w, blur, alpha in ((150, 70, 0.55), (90, 28, 0.8), (54, 0, 1.0)):
        m = Image.new("L", (S, S), 0)
        n_shape(ImageDraw.Draw(m), w)
        if blur:
            m = m.filter(ImageFilter.GaussianBlur(blur))
        m = m.point(lambda v: int(v * alpha))
        layer = color.convert("RGBA")
        layer.putalpha(m)
        out = Image.alpha_composite(out, layer)
    core = Image.new("L", (S, S), 0)
    n_shape(ImageDraw.Draw(core), 18)
    white = Image.new("RGBA", (S, S), (255, 255, 255, 0))
    white.putalpha(core.point(lambda v: int(v * 0.85)))
    return Image.alpha_composite(out, white)


def main():
    bg = gradient((24, 16, 48), (5, 5, 12)).convert("RGBA")
    # faint grid for a "cyber" feel
    grid = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    gd = ImageDraw.Draw(grid)
    for i in range(0, S, 64):
        gd.line((i, 0, i, S), fill=(139, 92, 246, 22), width=2)
        gd.line((0, i, S, i), fill=(139, 92, 246, 22), width=2)
    img = Image.alpha_composite(bg, grid)
    img = Image.alpha_composite(img, neon())

    frame = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(frame).rounded_rectangle((10, 10, S - 11, S - 11), 210,
                                            outline=(0, 240, 255, 140), width=10)
    img = Image.alpha_composite(img, frame.filter(ImageFilter.GaussianBlur(4)))

    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, S - 1, S - 1), 220, fill=255)
    final = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    final.paste(img, (0, 0), ImageChops.multiply(mask, img.getchannel("A")))

    os.makedirs(OUT, exist_ok=True)
    final.save(os.path.join(OUT, "icon.png"))
    final.save(os.path.join(OUT, "icon.ico"),
               sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print("icon written to", OUT)


if __name__ == "__main__":
    main()
