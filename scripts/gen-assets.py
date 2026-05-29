#!/usr/bin/env python3
"""
Generate brand icons and the social/Google thumbnail for जयपुर न्यूज़ (Jaipur News).

Produces (in the repo root):
  favicon.svg          – scalable favicon (red tile + "ज")
  favicon.ico          – multi-size .ico (16/32/48)
  favicon-16.png
  favicon-32.png
  apple-touch-icon.png – 180x180
  icon-192.png         – PWA / Android
  icon-512.png         – PWA / Android
  og-image.png         – 1200x630 social / Google thumbnail
  site.webmanifest     – web app manifest

Requires Pillow built with raqm (for Devanagari shaping) and the
Noto Sans Devanagari font. The font is fetched to /tmp if missing.

Run:  python3 scripts/gen-assets.py
"""
import os
import urllib.request
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# --- Brand palette (matches index.html :root) ---
BRAND       = (183, 28, 28)    # #b71c1c
BRAND_DARK  = (127, 0, 0)      # #7f0000
ACCENT      = (245, 180, 0)    # #f5b400
WHITE       = (255, 255, 255)

FONT_PATH = "/tmp/NotoSansDevanagari.ttf"
FONT_URL  = ("https://github.com/google/fonts/raw/main/ofl/"
             "notosansdevanagari/NotoSansDevanagari%5Bwdth%2Cwght%5D.ttf")


def ensure_font():
    if not os.path.exists(FONT_PATH):
        urllib.request.urlretrieve(FONT_URL, FONT_PATH)
    return FONT_PATH


def font(size, weight=700):
    f = ImageFont.truetype(ensure_font(), size)
    try:
        f.set_variation_by_axes([100, weight])  # [wdth, wght]
    except Exception:
        pass
    return f


def rounded_tile(size, radius_ratio=0.2, bg=BRAND, fg=WHITE, glyph="ज",
                 accent_bar=True):
    """A rounded-square brand tile with a centered Devanagari glyph."""
    scale = 4  # supersample for crisp edges
    s = size * scale
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    r = int(s * radius_ratio)
    d.rounded_rectangle([0, 0, s - 1, s - 1], radius=r, fill=bg)

    if accent_bar:
        bar_h = max(2, int(s * 0.055))
        d.rounded_rectangle(
            [int(s * 0.18), s - bar_h - int(s * 0.10),
             int(s * 0.82), s - int(s * 0.10)],
            radius=bar_h // 2, fill=ACCENT)

    fnt = font(int(s * 0.62), weight=800)
    bbox = d.textbbox((0, 0), glyph, font=fnt)
    gw, gh = bbox[2] - bbox[0], bbox[3] - bbox[1]
    gx = (s - gw) / 2 - bbox[0]
    gy = (s - gh) / 2 - bbox[1] - int(s * 0.04)
    d.text((gx, gy), glyph, font=fnt, fill=fg)

    return img.resize((size, size), Image.LANCZOS)


def gen_icons():
    base = rounded_tile(512)
    base.save(os.path.join(ROOT, "icon-512.png"))
    base.resize((192, 192), Image.LANCZOS).save(os.path.join(ROOT, "icon-192.png"))
    # Apple touch icon: no transparency, full-bleed rounded handled by iOS
    apple = rounded_tile(180, radius_ratio=0.0, accent_bar=True)
    bg = Image.new("RGBA", apple.size, BRAND + (255,))
    bg.alpha_composite(apple)
    bg.convert("RGB").save(os.path.join(ROOT, "apple-touch-icon.png"))
    base.resize((32, 32), Image.LANCZOS).save(os.path.join(ROOT, "favicon-32.png"))
    base.resize((16, 16), Image.LANCZOS).save(os.path.join(ROOT, "favicon-16.png"))
    # Multi-size ICO
    ico = rounded_tile(256, accent_bar=False)
    ico.save(os.path.join(ROOT, "favicon.ico"),
             sizes=[(16, 16), (32, 32), (48, 48)])
    print("icons written")


def gen_og():
    """1200x630 social / Google thumbnail."""
    W, H = 1200, 630
    sc = 2
    img = Image.new("RGB", (W * sc, H * sc), BRAND)
    d = ImageDraw.Draw(img)

    # Diagonal red gradient (brand -> brand-dark)
    for y in range(H * sc):
        t = y / (H * sc)
        col = tuple(int(BRAND[i] + (BRAND_DARK[i] - BRAND[i]) * t) for i in range(3))
        d.line([(0, y), (W * sc, y)], fill=col)

    # Subtle gold accent bars top & bottom (echoes header border)
    d.rectangle([0, 0, W * sc, 10 * sc], fill=ACCENT)
    d.rectangle([0, H * sc - 14 * sc, W * sc, H * sc], fill=ACCENT)

    # White logo tile with red "ज"
    tile = rounded_tile(170 * sc, radius_ratio=0.22, bg=WHITE, fg=BRAND,
                        accent_bar=False)
    tx, ty = 90 * sc, (H * sc - 170 * sc) // 2 - 30 * sc
    img.paste(tile, (tx, ty), tile)

    # Title
    title_f = font(96 * sc, weight=800)
    sub_f   = font(40 * sc, weight=600)
    url_f   = font(34 * sc, weight=700)

    text_x = tx + 170 * sc + 60 * sc
    d.text((text_x, ty + 6 * sc), "जयपुर न्यूज़", font=title_f, fill=WHITE)
    d.text((text_x, ty + 130 * sc),
           "जयपुर · राजस्थान · भारत की ताज़ा खबरें",
           font=sub_f, fill=(255, 235, 235))

    # URL chip near bottom
    chip = "news.manzill.com"
    cb = d.textbbox((0, 0), chip, font=url_f)
    cw, ch = cb[2] - cb[0], cb[3] - cb[1]
    pad = 24 * sc
    cx, cy = text_x, H * sc - 120 * sc
    d.rounded_rectangle([cx, cy, cx + cw + pad * 2, cy + ch + pad * 1.4],
                        radius=(ch + pad) // 2,
                        fill=(255, 255, 255, 255))
    d.text((cx + pad, cy + pad * 0.55 - cb[1]), chip, font=url_f, fill=BRAND)

    img.resize((W, H), Image.LANCZOS).save(os.path.join(ROOT, "og-image.png"))
    print("og-image written")


def gen_favicon_svg():
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
        '<rect width="64" height="64" rx="13" fill="#b71c1c"/>'
        '<rect x="14" y="50" width="36" height="5" rx="2.5" fill="#f5b400"/>'
        '<text x="50%" y="48%" font-size="40" text-anchor="middle" '
        'dominant-baseline="central" fill="#fff" '
        'font-family="\'Noto Sans Devanagari\',sans-serif" '
        'font-weight="bold">ज</text>'
        '</svg>\n'
    )
    with open(os.path.join(ROOT, "favicon.svg"), "w", encoding="utf-8") as fh:
        fh.write(svg)
    print("favicon.svg written")


def gen_manifest():
    manifest = '''{
  "name": "जयपुर न्यूज़ | Jaipur News",
  "short_name": "जयपुर न्यूज़",
  "description": "जयपुर, राजस्थान, भारत और दुनिया की ताज़ा खबरें हिंदी में",
  "start_url": "/",
  "display": "standalone",
  "background_color": "#fafafa",
  "theme_color": "#b71c1c",
  "lang": "hi-IN",
  "icons": [
    { "src": "/icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any maskable" },
    { "src": "/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any maskable" }
  ]
}
'''
    with open(os.path.join(ROOT, "site.webmanifest"), "w", encoding="utf-8") as fh:
        fh.write(manifest)
    print("site.webmanifest written")


if __name__ == "__main__":
    gen_favicon_svg()
    gen_icons()
    gen_og()
    gen_manifest()
    print("done")
