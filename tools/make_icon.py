"""Generates the NeonPaste icon (assets/icon.png + assets/icon.ico).

Run:  python tools/make_icon.py
"""
import os
from PIL import Image, ImageDraw, ImageFilter

S = 1024
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "assets")

CYAN = (0, 240, 255)
MAGENTA = (255, 43, 214)
BG_TOP = (18, 14, 40)
BG_BOT = (6, 6, 14)


def rounded_mask(size, radius):
    m = Image.new("L", (size, size), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, size - 1, size - 1), radius, fill=255)
    return m


def background():
    bg = Image.new("RGB", (S, S))
    d = ImageDraw.Draw(bg)
    for y in range(S):
        t = y / S
        c = tuple(int(BG_TOP[i] * (1 - t) + BG_BOT[i] * t) for i in range(3))
        d.line((0, y, S, y), fill=c)
    return bg


def neon_layer(draw_fn, color, width):
    """Draws a shape as a neon tube: wide blurred glow + bright core."""
    layer = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    for w, blur, alpha in ((width * 5, 60, 150), (width * 2.5, 22, 200), (width, 0, 255)):
        tmp = Image.new("RGBA", (S, S), (0, 0, 0, 0))
        draw_fn(ImageDraw.Draw(tmp), color + (alpha,), int(w))
        if blur:
            tmp = tmp.filter(ImageFilter.GaussianBlur(blur))
        layer = Image.alpha_composite(layer, tmp)
    # white-hot core
    core = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    draw_fn(ImageDraw.Draw(core), (255, 255, 255, 230), max(2, int(width * 0.35)))
    return Image.alpha_composite(layer, core)


def clipboard(d, col, w):
    d.rounded_rectangle((210, 250, 814, 870), 80, outline=col, width=w)
    d.rounded_rectangle((372, 175, 652, 310), 46, outline=col, width=w)
    d.ellipse((487, 205, 537, 255), outline=col, width=max(2, w // 2))
    for y, x2 in ((430, 660), (540, 600), (650, 640), (760, 520)):
        d.line((300, y, x2 - 220, y), fill=col, width=max(2, int(w * 0.8)))


def bolt(d, col, w):
    pts = [(640, 380), (520, 590), (620, 590), (560, 790), (730, 540), (625, 540), (640, 380)]
    d.line(pts, fill=col, width=w, joint="curve")


def main():
    img = background().convert("RGBA")
    img = Image.alpha_composite(img, neon_layer(clipboard, CYAN, 26))
    img = Image.alpha_composite(img, neon_layer(bolt, MAGENTA, 24))

    # thin neon frame around the tile
    frame = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(frame).rounded_rectangle((14, 14, S - 15, S - 15), 200,
                                            outline=(139, 92, 246, 160), width=8)
    img = Image.alpha_composite(img, frame.filter(ImageFilter.GaussianBlur(3)))

    final = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    final.paste(img, (0, 0), rounded_mask(S, 220))

    os.makedirs(OUT, exist_ok=True)
    final.save(os.path.join(OUT, "icon.png"))
    final.save(os.path.join(OUT, "icon.ico"),
               sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print("icon written to", OUT)


if __name__ == "__main__":
    main()
