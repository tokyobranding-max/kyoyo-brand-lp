"""EPUB用：ヨーロッパ編の写真の下に、説明文・撮影者・ライセンス・引用元を入れた画像を作る。

元にしているのは assets/note/v2/pXX_N.jpg（note用。下に古い説明の帯が付いている）。
その帯と、縁の色ずれ（数ピクセル）を切り落とし、新しい説明の帯を付け直す。
Wikimedia Commons の元画像が手に入ったら、SRC_DIR に同じ名前で置いて STRIP_ORIGINAL=False にすれば、
そのまま高画質版が作れる。

使い方: python3 make_images.py
"""
import csv
import os
from PIL import Image, ImageDraw, ImageFont, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.join(HERE, "..", "..", "assets", "note", "v2")
OUT_DIR = os.path.join(HERE, "images")
STRIP_ORIGINAL = True  # note用画像の下の帯を切り落とす

TARGET_W = 1600          # 横長写真の出力幅
MAX_PHOTO_H = 1600       # 縦長写真の写真部分の高さの上限
MIN_W = 1000             # 縦長写真でも、説明の帯はこの幅を確保する
FONT_M = "/usr/share/fonts/opentype/noto/NotoSansCJK-Medium.ttc"
FONT_B = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
FONT_R = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"


def find_photo_bottom(im):
    """note用画像で、写真が終わり白い帯が始まる行を探す。

    画像の下半分で、ほぼ真っ白な行が4行続く最初の位置を帯の始まりとみなす
    （帯の上端の余白）。白背景の商品写真で写真の途中が引っかかる場合は、
    帯の標準の高さで切る。
    """
    w, h = im.size
    g = im.convert("L")
    px = g.load()
    xs = range(10, w - 10, 3)

    def white(y):
        return sum(1 for x in xs if px[x, y] > 238) / len(xs) > 0.97

    cut = None
    for y in range(int(h * 0.5), h - 5):
        if all(white(y + i) for i in range(4)):
            cut = y
            break
    std = 70 if h < 740 else 79
    if cut is None or h - cut > 180:
        cut = h - std - 1
    return cut - 2  # 写真と帯の境目の1〜2行を外す


FALLBACK = "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"
MISSING = set("ł")  # Noto Sans CJK に無い文字（credits.tsv で確認済み）
_fb_cache = {}


def fb(font):
    key = font.size
    if key not in _fb_cache:
        _fb_cache[key] = ImageFont.truetype(FALLBACK, font.size)
    return _fb_cache[key]


def runs(text, font):
    """日本語フォントに無い文字だけ代わりのフォントで描くための区切り。"""
    out = []
    for ch in text:
        f = fb(font) if ch in MISSING else font
        if out and out[-1][1] is f:
            out[-1][0] += ch
        else:
            out.append([ch, f])
    return out


def tlen(draw, text, font):
    return sum(draw.textlength(t, font=f) for t, f in runs(text, font))


def draw_text(draw, xy, text, font, fill):
    x, y = xy
    base = font.getmetrics()[0]
    for t, f in runs(text, font):
        dy = base - f.getmetrics()[0]
        draw.text((x, y + dy), t, font=f, fill=fill)
        x += draw.textlength(t, font=f)


def wrap(draw, text, font, max_w):
    """日本語・URLとも1文字単位で折り返す。"""
    lines, cur = [], ""
    for ch in text:
        if tlen(draw, cur + ch, font) <= max_w:
            cur += ch
        else:
            lines.append(cur)
            cur = ch
    if cur:
        lines.append(cur)
    return lines


def make(row):
    src = Image.open(os.path.join(SRC_DIR, row["id"] + ".jpg")).convert("RGB")
    w, h = src.size
    if STRIP_ORIGINAL:
        bottom = find_photo_bottom(src)
        photo = src.crop((5, 3, w - 5, bottom))
    else:
        photo = src
    pw, ph = photo.size

    scale = TARGET_W / pw
    if ph * scale > MAX_PHOTO_H:
        scale = MAX_PHOTO_H / ph
    nw, nh = round(pw * scale), round(ph * scale)
    photo = photo.resize((nw, nh), Image.LANCZOS)
    if scale > 1.2:
        photo = photo.filter(ImageFilter.UnsharpMask(radius=1.6, percent=60, threshold=2))

    cw = max(nw, MIN_W)
    k = cw / TARGET_W
    k = max(k, 0.7)
    pad = round(44 * k)
    f_cap = ImageFont.truetype(FONT_B, round(42 * k), index=0)
    f_cred = ImageFont.truetype(FONT_R, round(28 * k), index=0)
    f_url = ImageFont.truetype(FONT_R, round(24 * k), index=0)

    tmp = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    text_w = cw - pad * 2
    cap_lines = wrap(tmp, row["caption"], f_cap, text_w)
    credit = f"{row['label']}：{row['author']}　／　ライセンス：{row['license']}　／　Wikimedia Commons"
    cred_lines = wrap(tmp, credit, f_cred, text_w)
    url_lines = wrap(tmp, "引用元：" + row["url"], f_url, text_w)

    lh_cap = round(f_cap.size * 1.45)
    lh_cred = round(f_cred.size * 1.55)
    lh_url = round(f_url.size * 1.5)
    gap1 = round(14 * k)
    gap2 = round(6 * k)
    strip_h = (pad * 0.8 + len(cap_lines) * lh_cap + gap1 + len(cred_lines) * lh_cred
               + gap2 + len(url_lines) * lh_url + pad * 0.8)
    strip_h = round(strip_h)

    canvas = Image.new("RGB", (cw, nh + strip_h), "white")
    canvas.paste(photo, ((cw - nw) // 2, 0))
    d = ImageDraw.Draw(canvas)
    y = nh + round(pad * 0.8)
    for ln in cap_lines:
        draw_text(d, (pad, y), ln, f_cap, (34, 34, 34))
        y += lh_cap
    y += gap1
    for ln in cred_lines:
        draw_text(d, (pad, y), ln, f_cred, (90, 90, 90))
        y += lh_cred
    y += gap2
    for ln in url_lines:
        draw_text(d, (pad, y), ln, f_url, (120, 120, 120))
        y += lh_url

    out = os.path.join(OUT_DIR, f"europe_{row['id']}.jpg")
    canvas.save(out, "JPEG", quality=90, optimize=True, progressive=True, dpi=(144, 144))
    return out, canvas.size


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    with open(os.path.join(HERE, "credits.tsv"), encoding="utf-8") as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    for row in rows:
        out, size = make(row)
        print(os.path.basename(out), size)


if __name__ == "__main__":
    main()
