#!/usr/bin/env python3
"""Gắn ảnh sản phẩm Munich (ảnh lấy từ munichgroup.vn, có sẵn trong
images/munich/) vào đầu các bài blog nói về một sản phẩm Munich cụ thể.

Ghép bài với sản phẩm theo mã sản phẩm có trong tên file bài
(vd: g650, ep11, s700, mn701). Bài không ghép được thì bỏ qua.
Chạy lại nhiều lần không bị nhân đôi (khối nằm giữa marker PRODUCT-IMG).
    python3 scripts/product-image.py
"""
import glob
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
START = "<!-- PRODUCT-IMG-START -->"
END = "<!-- PRODUCT-IMG-END -->"

CAPTION = {
    "vi": ("Sản phẩm", "Xem chi tiết sản phẩm", "/san-pham-munich.html"),
    "en": ("Product", "Product details", "/san-pham-munich.html"),
    "zh": ("产品", "查看产品详情", "/san-pham-munich.html"),
}


def load_products():
    src = open(os.path.join(ROOT, "js", "munich-products.js"), encoding="utf-8").read()
    prods = []
    for m in re.finditer(r'\{name:"([^"]+)",\s*slug:"([^"]+)",\s*cat:"[^"]*",\s*img:"([^"]+)"', src):
        name, slug, img = m.groups()
        if os.path.exists(os.path.join(ROOT, img)):
            prods.append((name, slug, img))
    return prods


def product_href(slug):
    """Trang sản phẩm riêng (san-pham/<slug>.html) nếu có, không thì trang danh mục."""
    if os.path.exists(os.path.join(ROOT, "san-pham", slug + ".html")):
        return f"/san-pham/{slug}.html"
    return "/san-pham/"


def _unused():
    prods = []
    return prods


def codes(text):
    """Mã sản phẩm: cụm chữ+số như g650, ep11, s700, mn701, uv20, a135."""
    toks = re.split(r"[^a-z0-9]+", text.lower())
    out = []
    for i, t in enumerate(toks):
        if re.fullmatch(r"[a-z]{1,4}\d{1,4}[a-z]?", t):
            out.append(t)
        elif re.fullmatch(r"\d{2,4}", t) and i > 0 and re.fullmatch(r"[a-z]{1,3}", toks[i - 1]):
            out.append(toks[i - 1] + t)  # "g-650" -> g650, "pu-s700" handled above
    return out


# Ghép cố định theo đầu tên bài (ưu tiên hơn ghép theo mã)
OVERRIDES = [
    ("munich-hf-", "bot-tang-cung-san-munich-hf"),
    ("munich-membrane-g68-", "munich-membrane-g68"),
    ("munich-clear-", "munich-clear"),
    ("munich-flex-sf", "chat-tram-khe-mot-thanh-phan-munich-flex-sf"),
    ("munich-epoxy-ep11", "son-munich-epoxy-ep11-he-lan"),
    ("munich-epoxy-resin", "keo-munich-epoxy-resin"),
    ("munich-grout-leving", "vua-tu-san-phang-munich-grout-leving"),
    ("munich-latex", "phu-gia-ket-noi-chong-tham-munich-latex"),
    ("munich-liquid-glass-2k", "munich-liquid-glass-2k"),
    ("munich-luxury-son-noi-that", "son-noi-that-sieu-bong"),
    ("munich-tile-g07", "munich-tile-g-7"),
    ("munich-walling", "munich-walling"),
    ("munich-g20-", "munich-g20-bo-25kg"),
    ("munich-water-plug", "xi-mang-dong-cung-nhanh-munich-water-plug"),
]


def match(post_slug, prods):
    if not post_slug.startswith("munich-"):
        return None
    by_slug = {slug: (name, img, slug) for name, slug, img in prods}
    for prefix, pslug in OVERRIDES:
        if post_slug.startswith(prefix) and pslug in by_slug:
            return by_slug[pslug]
    post_codes = codes(post_slug)
    for c in post_codes:
        for name, slug, img in prods:
            if c in codes(slug) or c in codes(name):
                return name, img, slug
    return None


def localized(lang, name, pslug):
    """Bài en/zh: dẫn tới trang sản phẩm cùng ngôn ngữ (en/san-pham, zh/san-pham) và dùng tên đã dịch."""
    if lang == "vi":
        return name, product_href(pslug)
    p = os.path.join(ROOT, lang, "san-pham", pslug + ".html")
    if not os.path.exists(p):
        return name, product_href(pslug)
    m = re.search(r"<h1>(.*?)</h1>", open(p, encoding="utf-8").read(), re.S)
    return (m.group(1).strip() if m else name), f"/{lang}/san-pham/{pslug}.html"


def block(lang, name, img, pslug):
    label, more, _ = CAPTION[lang]
    name, href = localized(lang, name, pslug)
    sep = "：" if lang == "zh" else ": "
    return (f'{START}\n<figure style="margin:18px 0;text-align:center">'
            f'<a href="{href}"><img src="/{img}" alt="{name}" loading="lazy" '
            f'style="max-width:100%;width:420px;height:auto;border-radius:10px;box-shadow:0 2px 10px rgba(0,0,0,.12)"></a>'
            f'<figcaption style="font-size:14px;color:#555;margin-top:6px">{label}{sep}<strong>{name}</strong> · '
            f'<a href="{href}">{more}</a></figcaption></figure>\n{END}')


def apply(path, lang, name, img, pslug):
    try:
        html = open(path, encoding="utf-8").read()
    except UnicodeDecodeError:
        print(f"skip (not UTF-8): {os.path.relpath(path, ROOT)}")
        return False
    b = block(lang, name, img, pslug)
    if START in html and END in html:
        out = re.sub(re.escape(START) + r".*?" + re.escape(END), b, html, flags=re.S)
    else:
        m = re.search(r"</h1>", html, re.I)
        if not m:
            return False
        out = html[:m.end()] + "\n" + b + html[m.end():]
    if out != html:
        open(path, "w", encoding="utf-8").write(out)
        return True
    return False


def main():
    prods = load_products()
    changed, unmatched = 0, []
    for path in sorted(glob.glob(os.path.join(ROOT, "blog", "munich-*.html"))):
        slug = os.path.basename(path)[:-5]
        hit = match(slug, prods)
        if not hit:
            unmatched.append(slug)
            continue
        name, img, pslug = hit
        for lang, folder in (("vi", "blog"), ("en", "en/blog"), ("zh", "zh/blog")):
            p = os.path.join(ROOT, folder, slug + ".html")
            if os.path.exists(p) and apply(p, lang, name, img, pslug):
                changed += 1
    print(f"product-image: updated {changed} file(s)")
    if unmatched:
        print("no product match:", ", ".join(unmatched))


if __name__ == "__main__":
    main()
