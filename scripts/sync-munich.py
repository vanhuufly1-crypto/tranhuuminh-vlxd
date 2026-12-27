#!/usr/bin/env python3
"""Đồng bộ sản phẩm từ web nhà máy munichgroup.vn về web Trần Hữu Minh.

Làm theo cách web nhà máy trình bày: mỗi sản phẩm một trang riêng
(san-pham/<slug>.html), trang danh mục chia theo nhóm (san-pham/index.html),
ảnh tải về images/munich/sp/. Thông tin liên hệ, giao hàng là của
Công ty TNHH XD & TM Trần Hữu Minh (nhà phân phối), không phải của nhà máy.

Chạy từ thư mục gốc website (cần mạng tới munichgroup.vn):
    python3 scripts/sync-munich.py
Chạy lại bao nhiêu lần cũng được; ảnh đã tải thì không tải lại.
"""
import html
import json
import os
import re
import urllib.request
from datetime import date
from html.parser import HTMLParser

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
API = "https://munichgroup.vn/wp-json/wc/store/v1/products?per_page=100&page={}"
SITE = "https://tranhuuminhvlxd.id.vn"
OUT_DIR = os.path.join(ROOT, "san-pham")
IMG_DIR = os.path.join(ROOT, "images", "munich", "sp")
PHONE, PHONE_SHOW = "0378679633", "0378.679.633"
COMPANY = "CÔNG TY TNHH XD & TM TRẦN HỮU MINH"
ADDRESS = "TDP Quyết Tiến, P. Nam Đồ Sơn, TP. Hải Phòng"
DELIVERY = "Miễn phí giao hàng nội thành Hải Phòng với đơn trên 5 triệu, giao trong 48 giờ."
UA = {"User-Agent": "Mozilla/5.0 (compatible; site-sync)"}

# Thứ tự nhóm giống menu web nhà máy
CAT_ORDER = ["Vật liệu chống thấm", "Sơn nước", "Sơn chống nóng", "Sơn Epoxy - Sơn PU", "Phụ gia xây dựng",
             "Vữa kỹ thuật - Keo xây dựng", "Sơn kim loại", "Sơn cầu đường",
             "Sơn sân thể thao Pickleball"]
CAT_ICON = {"Vật liệu chống thấm": "🛡️", "Sơn nước": "🎨", "Sơn chống nóng": "☀️", "Sơn Epoxy - Sơn PU": "🏭",
            "Phụ gia xây dựng": "💧", "Vữa kỹ thuật - Keo xây dựng": "🧱",
            "Sơn kim loại": "🔩", "Sơn cầu đường": "🛣️", "Sơn sân thể thao Pickleball": "🏓"}

# Dòng của nhà máy không áp dụng cho nhà phân phối (giao hàng, hotline, web nhà máy...)
DROP_LINE = re.compile(r"chính sách|ship cod|vận chuyển|thanh toán|cam kết gửi|kiểm tra hàng|"
                       r"hotline|liên hệ|munichgroup|website|email|zalo|đặt hàng|mua hàng|địa chỉ|"
                       r"công ty cổ phần|chi nhánh|cn miền|nhận báo giá|hoàn tiền|đổi trả|bảo hành|"
                       r"(?:\d[\s.]?){9,11}", re.I)

KEEP_TAGS = {"p", "ul", "ol", "li", "strong", "b", "em", "i", "h2", "h3", "h4",
             "table", "thead", "tbody", "tr", "td", "th", "br"}


class Cleaner(HTMLParser):
    """Giữ thẻ định dạng cơ bản, bỏ thuộc tính, link, ảnh, script, iframe."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "iframe", "noscript", "figure"):
            self.skip += 1
        elif not self.skip and tag in KEEP_TAGS:
            t = "h3" if tag == "h2" else tag
            self.out.append(f"<{t}>")

    def handle_endtag(self, tag):
        if tag in ("script", "style", "iframe", "noscript", "figure"):
            self.skip = max(0, self.skip - 1)
        elif not self.skip and tag in KEEP_TAGS and tag != "br":
            t = "h3" if tag == "h2" else tag
            self.out.append(f"</{t}>")

    def handle_data(self, data):
        if not self.skip:
            self.out.append(html.escape(data, quote=False))


def clean_html(raw):
    c = Cleaner()
    c.feed(raw or "")
    s = "".join(c.out)
    # bỏ phần giới thiệu công ty/địa chỉ nhà máy ở cuối mô tả
    cut = re.search(r"Công\s+Ty\s+Cổ\s+Phần|Nếu bạn cần (?:hỗ trợ|tư vấn)|hãy liên hệ ngay", s, re.I)
    if cut:
        s = re.sub(r"(<(p|strong|b|em|i|li|h3|h4)>\s*)+$", "", s[:cut.start()])
    # bỏ từng khối p/li/h có nội dung thuộc về nhà máy
    s = re.sub(r"<(p|li|h3|h4)>(.*?)</\1>",
               lambda m: "" if DROP_LINE.search(re.sub("<[^>]+>", "", m.group(2))) else m.group(0),
               s, flags=re.S)
    s = re.sub(r"<(p|li|h3|h4|strong|b|em|i)>\s*</\1>", "", s)
    s = re.sub(r"(<br>\s*){2,}", "<br>", s)
    return s.strip()


def plain(raw, limit=None):
    t = html.unescape(re.sub(r"<[^>]+>", " ", raw or ""))
    lines = [ln.strip() for ln in re.split(r"[\n\r]+|●", t)]
    lines = [ln for ln in lines if ln and not DROP_LINE.search(ln)]
    t = re.sub(r"\s+", " ", " • ".join(lines)).strip(" •")
    if limit and len(t) > limit:
        t = t[:limit].rsplit(" ", 1)[0] + "…"
    return t


def fetch_products():
    items, page = [], 1
    while True:
        req = urllib.request.Request(API.format(page), headers=UA)
        with urllib.request.urlopen(req, timeout=60) as r:
            batch = json.load(r)
        if not batch:
            break
        items += batch
        if len(batch) < 100:
            break
        page += 1
    return items


def norm_cat(name):
    return html.unescape(name).replace("\u2013", "-").strip()


def fetch_category_map():
    """slug sản phẩm -> tên nhóm, lấy theo từng nhóm của web nhà máy
    (danh sách sản phẩm của nhà máy không trả nhóm cho một số sản phẩm)."""
    base = "https://munichgroup.vn/wp-json/wc/store/v1/products"
    req = urllib.request.Request(base + "/categories?per_page=100", headers=UA)
    with urllib.request.urlopen(req, timeout=60) as r:
        cats = json.load(r)
    out = {}
    for c in cats:
        if not c.get("count"):
            continue
        req = urllib.request.Request(f"{base}?category={c['id']}&per_page=100", headers=UA)
        with urllib.request.urlopen(req, timeout=60) as r:
            for p in json.load(r):
                out.setdefault(p["slug"], norm_cat(c["name"]))
    return out


def get_images(p):
    os.makedirs(IMG_DIR, exist_ok=True)
    paths = []
    for i, im in enumerate(p.get("images", [])[:4]):
        src = im.get("src", "")
        ext = os.path.splitext(src.split("?")[0])[1].lower() or ".jpg"
        if ext not in (".jpg", ".jpeg", ".png", ".webp"):
            continue
        name = f"{p['slug']}-{i + 1}{ext}"
        dest = os.path.join(IMG_DIR, name)
        if not os.path.exists(dest):
            try:
                req = urllib.request.Request(src, headers=UA)
                with urllib.request.urlopen(req, timeout=60) as r:
                    data = r.read()
                if len(data) > 500:
                    open(dest, "wb").write(data)
            except Exception as e:  # ảnh lỗi thì bỏ qua, không dừng cả lượt
                print("  image skip:", src, e)
                continue
        if os.path.exists(dest):
            paths.append("/images/munich/sp/" + name)
    return paths


def cat_of(p, cmap=None):
    cats = [norm_cat(c["name"]) for c in p.get("categories", [])]
    if cmap and p["slug"] in cmap:
        cats.append(cmap[p["slug"]])
    for c in CAT_ORDER:
        if c in cats:
            return c
    return cats[0] if cats else "Sản phẩm khác"


def slugify(s):
    s = s.lower()
    for a, b in (("àáạảãâầấậẩẫăằắặẳẵ", "a"), ("èéẹẻẽêềếệểễ", "e"), ("ìíịỉĩ", "i"),
                 ("òóọỏõôồốộổỗơờớợởỡ", "o"), ("ùúụủũưừứựửữ", "u"), ("ỳýỵỷỹ", "y"), ("đ", "d")):
        for ch in a:
            s = s.replace(ch, b)
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


CSS = """*{box-sizing:border-box;margin:0;padding:0}
body{font-family:Arial,sans-serif;line-height:1.65;color:#333;background:#fafafa}
.wrap{max-width:1080px;margin:auto;padding:16px 18px 40px}
.top{background:#c0202c;color:#fff}
.top .wrap{display:flex;flex-wrap:wrap;gap:10px 18px;align-items:center;justify-content:space-between;padding:10px 18px}
.top a{color:#fff;text-decoration:none;font-weight:bold}
.top nav a{margin-right:14px;font-weight:normal}
.crumb{font-size:13px;color:#777;margin:14px 0}
.crumb a{color:#c0202c;text-decoration:none}
h1{color:#c0202c;font-size:1.55em;line-height:1.3;margin-bottom:10px}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:26px;align-items:start}
.gal img{width:100%;border-radius:12px;background:#fff;border:1px solid #eee}
.thumbs{display:flex;gap:8px;margin-top:8px}
.thumbs img{width:70px;height:70px;object-fit:cover;border-radius:8px;border:1px solid #ddd;cursor:pointer}
.short{background:#fff;border:1px solid #eee;border-radius:12px;padding:14px 16px;margin-bottom:14px}
.cat{display:inline-block;background:#fdecee;color:#c0202c;border-radius:20px;padding:3px 12px;font-size:13px;margin-bottom:10px;text-decoration:none}
.buy{background:#fff7e6;border:1px solid #f3d08a;border-radius:12px;padding:14px 16px}
.buy .price{font-weight:bold;color:#c0202c;font-size:1.1em;margin-bottom:8px}
.btns{display:flex;flex-wrap:wrap;gap:10px;margin:10px 0}
.btns a{flex:1;min-width:140px;text-align:center;padding:12px;border-radius:30px;color:#fff;font-weight:bold;text-decoration:none}
.b-call{background:#e74c3c}.b-zalo{background:#0068ff}
.buy small{color:#7a5b00}
.desc{background:#fff;border:1px solid #eee;border-radius:12px;padding:18px 22px;margin-top:26px}
.desc h2{color:#c0202c;font-size:1.25em;margin-bottom:10px;border-left:4px solid #e94560;padding-left:10px}
.desc h3,.desc h4{color:#333;margin:16px 0 6px}
.desc p{margin:8px 0}.desc ul,.desc ol{margin:8px 0 8px 22px}
.desc table{border-collapse:collapse;width:100%;margin:10px 0;font-size:14px}
.desc td,.desc th{border:1px solid #ddd;padding:6px 8px;text-align:left;vertical-align:top}
.src{font-size:12px;color:#999;margin-top:12px}
.rel{margin-top:26px}.rel h2{color:#c0202c;font-size:1.2em;margin-bottom:10px}
.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(180px,1fr));gap:14px}
.card{background:#fff;border:1px solid #eee;border-radius:12px;padding:10px;text-decoration:none;color:#333;display:flex;flex-direction:column}
.card:hover{box-shadow:0 3px 12px rgba(0,0,0,.1)}
.card img{width:100%;aspect-ratio:1;object-fit:contain;background:#fff;border-radius:8px}
.card b{font-size:14px;margin-top:8px;line-height:1.35}
.card span{font-size:12px;color:#c0202c;margin-top:4px}
.sec{margin-top:30px}.sec h2{color:#c0202c;font-size:1.25em;margin-bottom:12px;border-left:4px solid #e94560;padding-left:10px}
.catnav{display:flex;flex-wrap:wrap;gap:8px;margin:14px 0}
.catnav a{background:#fff;border:1px solid #e3c0c4;color:#c0202c;border-radius:20px;padding:6px 14px;text-decoration:none;font-size:14px}
footer{background:#222;color:#bbb;font-size:14px;margin-top:40px}
footer .wrap{padding:22px 18px}footer strong{color:#fff}footer a{color:#ffd166}
@media(max-width:760px){.grid{grid-template-columns:1fr}.gal>img{max-height:380px;object-fit:contain}h1{font-size:1.3em}.top .wrap{padding:8px 12px;gap:4px 10px}.top a{font-size:14px}.top nav a{margin-right:8px;font-size:13px}.cards{grid-template-columns:repeat(2,1fr);gap:10px}}"""


def header():
    return (f'<div class="top"><div class="wrap"><a href="/">🏠 Trần Hữu Minh – NPP Munich Hải Phòng</a>'
            f'<nav><a href="/san-pham/">Sản phẩm</a><a href="/blog/">Kiến thức</a>'
            f'<a href="/huong-dan-thi-cong.html">Hướng dẫn thi công</a><a href="/lien-he.html">Liên hệ</a>'
            f'<a href="tel:{PHONE}">📞 {PHONE_SHOW}</a></nav></div></div>')


def footer():
    return (f'<footer><div class="wrap"><strong>{COMPANY}</strong> – Nhà phân phối chính thức sản phẩm Munich tại Hải Phòng<br>'
            f'📍 {ADDRESS}<br>📞 Hotline/Zalo: <a href="tel:{PHONE}">{PHONE_SHOW}</a> · 🌐 <a href="{SITE}/">tranhuuminhvlxd.id.vn</a><br>'
            f'⏰ Mở cửa 7:00–17:00 tất cả các ngày, kể cả Chủ nhật · 🚚 {DELIVERY}</div></footer>')


def page(title, desc, canonical, body, extra_head=""):
    return f"""<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1.0">
<title>{html.escape(title)}</title>
<meta name="description" content="{html.escape(desc)}">
<link rel="canonical" href="{canonical}">
<meta property="og:title" content="{html.escape(title)}">
<meta property="og:description" content="{html.escape(desc)}">
<meta property="og:url" content="{canonical}">
{extra_head}<style>{CSS}</style>
</head>
<body>
{header()}
<div class="wrap">
{body}
</div>
{footer()}
</body>
</html>
"""


def card(p, imgs):
    img = imgs[0] if imgs else "/images/og-image.jpg"
    return (f'<a class="card" href="/san-pham/{p["slug"]}.html"><img src="{img}" alt="{html.escape(p["name"])}" loading="lazy">'
            f'<b>{html.escape(p["name"])}</b><span>Xem chi tiết →</span></a>')


def product_page(p, imgs, cat, related):
    name = html.escape(p["name"])
    short_txt = plain(p.get("short_description"), 400) or plain(p.get("description"), 300)
    meta = f"{p['name']} chính hãng tại Hải Phòng – {plain(p.get('short_description') or p.get('description'), 120)} Hotline/Zalo {PHONE_SHOW}."
    gal = ""
    if imgs:
        gal = f'<img id="mainimg" src="{imgs[0]}" alt="{name}">'
        if len(imgs) > 1:
            gal += '<div class="thumbs">' + "".join(
                f'<img src="{u}" alt="{name} ảnh {i + 1}" onclick="document.getElementById(\'mainimg\').src=this.src">'
                for i, u in enumerate(imgs)) + "</div>"
    desc_html = clean_html(p.get("description")) or f"<p>{html.escape(short_txt)}</p>"
    ld = {"@context": "https://schema.org", "@type": "Product", "name": p["name"],
          "image": [SITE + u for u in imgs], "description": short_txt,
          "brand": {"@type": "Brand", "name": "Munich"}, "category": cat}
    rel = "".join(card(r, ri) for r, ri in related)
    body = f"""<div class="crumb"><a href="/">Trang chủ</a> › <a href="/san-pham/">Sản phẩm Munich</a> › <a href="/san-pham/#{slugify(cat)}">{html.escape(cat)}</a> › {name}</div>
<div class="grid">
<div class="gal">{gal}</div>
<div>
<a class="cat" href="/san-pham/#{slugify(cat)}">{CAT_ICON.get(cat, "📦")} {html.escape(cat)}</a>
<h1>{name}</h1>
<div class="short">{html.escape(short_txt)}</div>
<div class="buy">
<div class="price">💰 Giá: liên hệ để nhận báo giá nhà phân phối</div>
<div class="btns"><a class="b-call" href="tel:{PHONE}">📞 Gọi {PHONE_SHOW}</a><a class="b-zalo" href="https://zalo.me/{PHONE}" target="_blank" rel="noopener">💬 Nhắn Zalo</a></div>
<small>🚚 {DELIVERY}<br>✅ Hàng chính hãng Munich · Tư vấn kỹ thuật, khảo sát miễn phí</small>
</div>
</div>
</div>
<div class="desc"><h2>Thông tin sản phẩm</h2>
{desc_html}
<p class="src">Thông tin kỹ thuật theo nhà sản xuất Munich (munichgroup.vn).</p></div>
{f'<div class="rel"><h2>Sản phẩm cùng nhóm {html.escape(cat)}</h2><div class="cards">{rel}</div></div>' if rel else ''}"""
    return page(f"{p['name']} chính hãng | NPP Munich Hải Phòng – Trần Hữu Minh", meta,
                f"{SITE}/san-pham/{p['slug']}.html", body,
                f'<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>\n')


def index_page(groups):
    nav = "".join(f'<a href="#{slugify(c)}">{CAT_ICON.get(c, "📦")} {html.escape(c)} ({len(items)})</a>'
                  for c, items in groups)
    secs = "".join(
        f'<div class="sec" id="{slugify(c)}"><h2>{CAT_ICON.get(c, "📦")} {html.escape(c)}</h2>'
        f'<div class="cards">{"".join(card(p, im) for p, im in items)}</div></div>'
        for c, items in groups)
    total = sum(len(i) for _, i in groups)
    body = f"""<div class="crumb"><a href="/">Trang chủ</a> › Sản phẩm Munich</div>
<h1>Sản phẩm Munich chính hãng – {total} sản phẩm</h1>
<p>{COMPANY} là nhà phân phối sản phẩm Munich tại Hải Phòng, có đủ các dòng vật liệu chống thấm, sơn nước, sơn chống nóng, sơn epoxy – PU, phụ gia chống thấm, vữa kỹ thuật – keo xây dựng, sơn kim loại, sơn cầu đường và sơn sân thể thao. Gọi/Zalo <a href="tel:{PHONE}">{PHONE_SHOW}</a> để được tư vấn và báo giá.</p>
<div class="catnav">{nav}</div>
{secs}"""
    return page(f"Sản phẩm Munich chính hãng – {total} sản phẩm | NPP Munich Hải Phòng",
                f"Danh mục {total} sản phẩm Munich chính hãng theo nhóm: chống thấm, sơn nước, chống nóng, epoxy, phụ gia chống thấm, vữa kỹ thuật, sơn kim loại, cầu đường, sân thể thao. Hotline {PHONE_SHOW}.",
                f"{SITE}/san-pham/", body)


def update_sitemap(slugs):
    path = os.path.join(ROOT, "sitemap.xml")
    if not os.path.exists(path):
        return
    s = open(path, encoding="utf-8").read()
    today = date.today().isoformat()
    urls = [f"{SITE}/san-pham/"] + [f"{SITE}/san-pham/{x}.html" for x in slugs]
    block = "<!-- SAN-PHAM-START -->\n" + "".join(
        f"  <url><loc>{u}</loc><lastmod>{today}</lastmod><changefreq>weekly</changefreq><priority>0.8</priority></url>\n"
        for u in urls) + "<!-- SAN-PHAM-END -->"
    if "<!-- SAN-PHAM-START -->" in s:
        s = re.sub(r"<!-- SAN-PHAM-START -->.*?<!-- SAN-PHAM-END -->", block, s, flags=re.S)
    else:
        s = s.replace("</urlset>", block + "\n</urlset>")
    open(path, "w", encoding="utf-8").write(s)


def main():
    prods = [p for p in fetch_products() if p.get("slug") and p.get("name")]
    print(f"factory products: {len(prods)}")
    os.makedirs(OUT_DIR, exist_ok=True)
    try:
        cmap = fetch_category_map()
    except Exception as e:
        print("category map skip:", e)
        cmap = {}
    data = []
    for p in prods:
        p["name"] = html.unescape(p["name"])
        data.append((p, get_images(p), cat_of(p, cmap)))
    order = {c: i for i, c in enumerate(CAT_ORDER)}
    data.sort(key=lambda t: (order.get(t[2], 99), t[0]["name"]))
    groups = []
    for p, imgs, cat in data:
        if not groups or groups[-1][0] != cat:
            groups.append((cat, []))
        groups[-1][1].append((p, imgs))
    for p, imgs, cat in data:
        same = [(q, qi) for q, qi, qc in data if qc == cat and q["slug"] != p["slug"]][:8]
        out = product_page(p, imgs, cat, same)
        dest = os.path.join(OUT_DIR, p["slug"] + ".html")
        old = open(dest, encoding="utf-8").read() if os.path.exists(dest) else None
        if old != out:
            open(dest, "w", encoding="utf-8").write(out)
    open(os.path.join(OUT_DIR, "index.html"), "w", encoding="utf-8").write(index_page(groups))
    update_sitemap([p["slug"] for p, _, _ in data])
    print(f"pages: {len(data)} products in {len(groups)} groups -> san-pham/")


if __name__ == "__main__":
    main()
