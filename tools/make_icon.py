from __future__ import annotations
from pathlib import Path
from PIL import Image, ImageDraw

RED = (239, 68, 68)
RED_DARK = (185, 28, 28)
WHITE = (255, 255, 255)
GREY = (254, 202, 202)

def draw(size):
    scale = 8
    s = size * scale
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, s - 1, s - 1], radius=int(s * 0.22), fill=RED)
    d.rounded_rectangle([int(s * 0.035)] * 2 + [s - int(s * 0.035)] * 2,
                        radius=int(s * 0.19), outline=RED_DARK, width=int(s * 0.012))
    # shredder: body + paper going in
    d.rectangle([int(s*0.22), int(s*0.46), int(s*0.78), int(s*0.76)], fill=WHITE)
    d.rectangle([int(s*0.30), int(s*0.54), int(s*0.70), int(s*0.58)], fill=GREY)
    d.rectangle([int(s*0.30), int(s*0.63), int(s*0.70), int(s*0.67)], fill=GREY)
    # paper sheet
    d.rectangle([int(s*0.34), int(s*0.22), int(s*0.66), int(s*0.42)], fill=GREY)
    # shred strips
    for i in range(4):
        x = int(s*0.28) + i * int(s*0.12)
        d.rectangle([x, int(s*0.78), x + int(s*0.05), int(s*0.84)], fill=WHITE)
    return img.resize((size, size), Image.LANCZOS)

def main():
    root = Path(__file__).resolve().parent.parent
    assets = root / "assets"
    assets.mkdir(exist_ok=True)
    master = draw(1024)
    master.save(assets / "shredit.ico", sizes=[(16,16),(32,32),(48,48),(64,64),(128,128),(256,256)])
    (root / "docs").mkdir(exist_ok=True)
    master.resize((256,256), Image.LANCZOS).save(root / "docs" / "icon.png")
    print("icon written")

if __name__ == "__main__":
    main()
