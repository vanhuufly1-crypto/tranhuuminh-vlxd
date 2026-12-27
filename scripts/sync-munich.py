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
                       r"công ty cổ phần|chi nhánh|cn miền|nhận báo giá|hoàn tiền|đổi trả|bảo hành|giá tốt nhất|giá rẻ|"
                       r"số điện thoại|gọi lại tư vấn|để lại tên|giá ưu đãi|giá cực tốt|kho nhà máy|tự hào là đơn vị|giá bán cạnh tranh|chần chừ|công ty cp|trực tiếp sản xuất|chỉ có các sản phẩm chính hãng|như tại xưởng|chính hãng|vui lòng\s*$|"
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
    cut = re.search(r"Công\s+Ty\s+Cổ\s+Phần|Nếu bạn cần (?:hỗ trợ|tư vấn)|(?:hãy )?liên hệ ngay", s, re.I)
    # đoạn mời mua hàng của nhà máy ở phần cuối mô tả ("Mua ... ở đâu", "Anh em cần ...")
    for m in re.finditer(r"Mua [^<]{0,90}ở đâu|Anh em (?:cần|muốn|đang cần)|Nếu (?:Quý khách|bạn) (?:cần|mong muốn)|"
                         r"Để (?:sở hữu|đặt mua|tìm hiểu thêm)|(?:Nếu )?bạn muốn (?:sở hữu|được tư vấn)|Quý khách cần|với (?:mức )?giá (?:tốt|rẻ) nhất|giá nhà máy|Địa chỉ (?:sản xuất|mua|bán)", s, re.I):
        if m.start() > len(s) * 0.5 and (not cut or m.start() < cut.start()):
            cut = m
            break
    if cut:
        s = re.sub(r"(<(p|strong|b|em|i|li|h3|h4)>\s*)+$", "", s[:cut.start()])
        s = re.sub(r"\s+(?:và|hoặc)\s*$", ".", s)
    # dòng chữ trơn (nằm trong div của nhà máy) mang nội dung quảng cáo/liên hệ
    s = "\n".join(ln for ln in s.split("\n") if "<" in ln or not DROP_LINE.search(ln))
    # khối cuối bị cắt dở thì đóng lại để còn lọc được
    for t in ("p", "li", "h3", "h4"):
        if s.rfind(f"<{t}>") > s.rfind(f"</{t}>"):
            s += f"</{t}>"
    # bỏ câu mời liên hệ/đặt mua của nhà máy ở cuối khối ("... vui lòng" + link liên hệ)
    s = re.sub(r"(<(?:p|li)>|\.)[^.<>]*?vui lòng\s*(?=</(?:p|li)>)", lambda m: m.group(1) if m.group(1) == "." else m.group(1), s)
    # bỏ từng khối p/li/h có nội dung thuộc về nhà máy
    s = re.sub(r"<(p|li|h2|h3|h4)>(.*?)</\1>",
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
.langbar{font-size:13px;text-align:right;color:#777}.langbar a{color:#c0202c;text-decoration:none}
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


# ---------- Ngôn ngữ: vi (gốc), en, zh ----------
LANGS = ("vi", "en", "zh")
I18N_FILE = os.path.join(ROOT, "data", "munich-i18n.json")
MISSING_FILE = os.path.join(ROOT, "data", "munich-i18n-missing.json")
VN_CHARS = re.compile("[À-ỹđĐ]")

UI = {
 "vi": dict(html="vi", prefix="", home="/", blog="/blog/", brand="🏠 Trần Hữu Minh – NPP Munich Hải Phòng",
   nav=[("Sản phẩm", "/san-pham/"), ("Kiến thức", "/blog/"), ("Hướng dẫn thi công", "/huong-dan-thi-cong.html"), ("Liên hệ", "/lien-he.html")],
   company=COMPANY, company_tail="Nhà phân phối chính thức sản phẩm Munich tại Hải Phòng", address=ADDRESS,
   hours="Mở cửa 7:00–17:00 tất cả các ngày, kể cả Chủ nhật", delivery=DELIVERY,
   home_t="Trang chủ", prods_t="Sản phẩm Munich", more="Xem chi tiết →", img_alt="ảnh",
   price="💰 Giá: liên hệ để nhận báo giá nhà phân phối", call="📞 Gọi", zalo="💬 Nhắn Zalo",
   genuine="✅ Hàng chính hãng Munich · Tư vấn kỹ thuật, khảo sát miễn phí", info="Thông tin sản phẩm",
   src="Thông tin kỹ thuật theo nhà sản xuất Munich (munichgroup.vn).", same="Sản phẩm cùng nhóm",
   p_title="{name} chính hãng | NPP Munich Hải Phòng – Trần Hữu Minh",
   p_meta="{name} chính hãng tại Hải Phòng – {short} Hotline/Zalo {phone}.",
   i_h1="Sản phẩm Munich chính hãng – {n} sản phẩm",
   i_intro="{company} là nhà phân phối sản phẩm Munich tại Hải Phòng, có đủ các dòng vật liệu chống thấm, sơn nước, sơn chống nóng, sơn epoxy – PU, phụ gia chống thấm, vữa kỹ thuật – keo xây dựng, sơn kim loại, sơn cầu đường và sơn sân thể thao. Gọi/Zalo {tel} để được tư vấn và báo giá.",
   i_title="Sản phẩm Munich chính hãng – {n} sản phẩm | NPP Munich Hải Phòng",
   i_meta="Danh mục {n} sản phẩm Munich chính hãng theo nhóm: chống thấm, sơn nước, chống nóng, epoxy, phụ gia chống thấm, vữa kỹ thuật, sơn kim loại, cầu đường, sân thể thao. Hotline {phone}."),
 "en": dict(html="en", prefix="/en", home="/en/", blog="/en/blog/", brand="🏠 Tran Huu Minh – Munich Distributor, Hai Phong",
   nav=[("Products", "/en/san-pham/"), ("Articles", "/en/blog/"), ("Home", "/en/")],
   company="Tran Huu Minh Trading and Construction Company Limited (CÔNG TY TNHH XD & TM TRẦN HỮU MINH)",
   company_tail="Official distributor of Munich products in Hai Phong", address="TDP Quyết Tiến, Nam Đồ Sơn Ward, Hai Phong, Vietnam",
   hours="Open 7:00–17:00 every day, including Sundays",
   delivery="Free delivery within Hai Phong city for orders over 5 million VND, delivered within 48 hours.",
   home_t="Home", prods_t="Munich products", more="View details →", img_alt="image",
   price="💰 Price: contact us for a distributor quotation", call="📞 Call", zalo="💬 Zalo chat",
   genuine="✅ Genuine Munich products · Free technical advice and site survey", info="Product information",
   src="Technical information from the manufacturer Munich (munichgroup.vn), translated from Vietnamese.", same="Other products in",
   p_title="{name} – genuine Munich | Distributor in Hai Phong – Tran Huu Minh",
   p_meta="{name}, genuine Munich product in Hai Phong, Vietnam – {short} Hotline/Zalo {phone}.",
   i_h1="Genuine Munich products – {n} products",
   i_intro="{company} is a distributor of Munich products in Hai Phong, Vietnam, carrying the full range: waterproofing materials, water-based paints, heat-reflective paints, epoxy and PU paints, construction admixtures, technical mortars and adhesives, metal paints, road marking paints and sports court paints. Call/Zalo {tel} for advice and a quotation.",
   i_title="Genuine Munich products – {n} products | Munich distributor in Hai Phong",
   i_meta="Catalogue of {n} genuine Munich products by group: waterproofing, paints, heat-reflective, epoxy, admixtures, mortars, metal, road marking, sports courts. Hotline {phone}."),
 "zh": dict(html="zh-Hans", prefix="/zh", home="/zh/", blog="/zh/blog/", brand="🏠 Trần Hữu Minh – 海防 Munich 经销商",
   nav=[("产品", "/zh/san-pham/"), ("文章", "/zh/blog/"), ("首页", "/zh/")],
   company="Trần Hữu Minh 贸易与建筑有限责任公司（CÔNG TY TNHH XD & TM TRẦN HỮU MINH）",
   company_tail="Munich 产品海防官方经销商", address="越南海防市南涂山坊 TDP Quyết Tiến",
   hours="每天 7:00–17:00 营业，周日照常", delivery="海防市内订单满 500 万越南盾免费送货，48 小时内送达。",
   home_t="首页", prods_t="Munich 产品", more="查看详情 →", img_alt="图片",
   price="💰 价格：请联系我们获取经销商报价", call="📞 致电", zalo="💬 Zalo 咨询",
   genuine="✅ Munich 正品 · 免费技术咨询与现场勘察", info="产品信息",
   src="技术信息来自生产商 Munich（munichgroup.vn），由越南语翻译。", same="同类产品：",
   p_title="{name} – Munich 正品 | 海防经销商 Trần Hữu Minh",
   p_meta="{name}，越南海防 Munich 正品 – {short} 热线/Zalo {phone}。",
   i_h1="Munich 正品 – 共 {n} 款产品",
   i_intro="{company} 是 Munich 产品在越南海防的经销商，产品齐全：防水材料、水性涂料、隔热涂料、环氧与聚氨酯涂料、建筑外加剂、特种砂浆与建筑胶、金属漆、道路标线漆及运动场地涂料。欢迎致电/Zalo {tel} 咨询报价。",
   i_title="Munich 正品 – 共 {n} 款产品 | 海防 Munich 经销商",
   i_meta="Munich 正品目录，共 {n} 款，按类别：防水、涂料、隔热、环氧、外加剂、砂浆、金属漆、道路标线、运动场地。热线 {phone}。"),
}
CAT_TR = {
 "Vật liệu chống thấm": ("Waterproofing materials", "防水材料"),
 "Sơn nước": ("Water-based paints", "水性涂料"),
 "Sơn chống nóng": ("Heat-reflective paints", "隔热涂料"),
 "Sơn Epoxy - Sơn PU": ("Epoxy & PU paints", "环氧与聚氨酯涂料"),
 "Phụ gia xây dựng": ("Construction admixtures", "建筑外加剂"),
 "Vữa kỹ thuật - Keo xây dựng": ("Technical mortars & construction adhesives", "特种砂浆与建筑胶"),
 "Sơn kim loại": ("Metal paints", "金属漆"),
 "Sơn cầu đường": ("Road marking paints", "道路标线漆"),
 "Sơn sân thể thao Pickleball": ("Sports court & Pickleball paints", "运动场地（匹克球）涂料"),
 "Sản phẩm khác": ("Other products", "其他产品"),
}
LANG_NAME = {"vi": "Tiếng Việt", "en": "English", "zh": "中文"}
_TR = None
MISSING = set()


def norm_text(t):
    return re.sub(r"\s+", " ", t).strip()


PACK = {"en": {"Bao": "Bag", "Lon": "Tin", "Can": "Can", "Chai": "Bottle", "Tank": "Tank"},
        "zh": {"Bao": "袋装", "Lon": "罐装", "Can": "桶装", "Chai": "瓶装", "Tank": "吨桶"}}


def pack_units(text, lang):
    """Dòng quy cách không dấu ("Bao 25 kg", "Can 5 lit", "1.05 kg/lit") -> đơn vị theo ngôn ngữ."""
    m = re.match(r"^(\s*●?\s*)(Bao|Lon|Can|Chai|Tank)(\s*\d)", text)
    if m:
        text = m.group(1) + PACK[lang][m.group(2)] + " " + text[m.end(2):].lstrip()
    if lang == "zh":
        text = re.sub(r":(\s*)$", r"：\1", text)
    return re.sub(r"(?<=[\d/])\s*lit\b", lambda x: (" L" if x.group(0)[:1].isspace() else "L"), text)


def tr(text, lang):
    """Dịch 1 đoạn chữ theo bảng dịch đã lưu (data/munich-i18n.json)."""
    global _TR
    if lang == "vi":
        return text
    if _TR is None:
        _TR = json.load(open(I18N_FILE, encoding="utf-8")) if os.path.exists(I18N_FILE) else {}
    key = norm_text(text)
    if not key:
        return text
    hit = _TR.get(key, {}).get(lang)
    if hit:
        return hit
    if not VN_CHARS.search(key):
        return pack_units(text, lang)
    MISSING.add(key)
    return text


def tr_html(h, lang):
    if lang == "vi":
        return h
    def rep(m):
        raw = html.unescape(m.group(0))
        if not raw.strip():
            return m.group(0)
        lead = raw[:len(raw) - len(raw.lstrip())]
        trail = raw[len(raw.rstrip()):]
        return lead + html.escape(tr(raw, lang), quote=False) + trail
    return re.sub(r"(?<=>)[^<]+|^[^<]+", rep, h)


def cat_name(cat, lang):
    if lang == "vi":
        return cat
    en, zh = CAT_TR.get(cat, (cat, cat))
    return en if lang == "en" else zh


def path_of(lang, slug=None):
    base = UI[lang]["prefix"] + "/san-pham/"
    return base + (f"{slug}.html" if slug else "")


def alt_links(slug):
    return "".join(f'<link rel="alternate" hreflang="{UI[l]["html"]}" href="{SITE}{path_of(l, slug)}">\n' for l in LANGS) + \
        f'<link rel="alternate" hreflang="x-default" href="{SITE}{path_of("vi", slug)}">\n'


def lang_bar(lang, slug):
    parts = [f"<strong>{LANG_NAME[l]}</strong>" if l == lang else f'<a href="{path_of(l, slug)}" hreflang="{UI[l]["html"]}">{LANG_NAME[l]}</a>'
             for l in LANGS]
    return '<div class="langbar">🌐 ' + " | ".join(parts) + "</div>"


def header(lang, slug=None):
    u = UI[lang]
    nav = "".join(f'<a href="{h}">{t}</a>' for t, h in u["nav"])
    return (f'<div class="top"><div class="wrap"><a href="{u["home"]}">{u["brand"]}</a>'
            f'<nav>{nav}<a href="tel:{PHONE}">📞 {PHONE_SHOW}</a></nav></div></div>'
            f'<div class="wrap" style="padding-top:6px;padding-bottom:0">{lang_bar(lang, slug)}</div>')


def footer(lang):
    u = UI[lang]
    return (f'<footer><div class="wrap"><strong>{html.escape(u["company"])}</strong> – {u["company_tail"]}<br>'
            f'📍 {u["address"]}<br>📞 Hotline/Zalo: <a href="tel:{PHONE}">{PHONE_SHOW}</a> · 🌐 <a href="{SITE}{u["home"]}">tranhuuminhvlxd.id.vn</a><br>'
            f'⏰ {u["hours"]} · 🚚 {u["delivery"]}</div></footer>')


def page(lang, slug, title, desc, body, extra_head=""):
    canonical = SITE + path_of(lang, slug)
    return f"""<!DOCTYPE html>
<html lang="{UI[lang]["html"]}">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1.0">
<title>{html.escape(title)}</title>
<meta name="description" content="{html.escape(desc)}">
<link rel="canonical" href="{canonical}">
{alt_links(slug)}<meta property="og:title" content="{html.escape(title)}">
<meta property="og:description" content="{html.escape(desc)}">
<meta property="og:url" content="{canonical}">
{extra_head}<style>{CSS}</style>
</head>
<body>
{header(lang, slug)}
<div class="wrap">
{body}
</div>
{footer(lang)}
</body>
</html>
"""


def card(p, imgs, lang):
    img = imgs[0] if imgs else "/images/og-image.jpg"
    name = html.escape(tr(p["name"], lang))
    return (f'<a class="card" href="{path_of(lang, p["slug"])}"><img src="{img}" alt="{name}" loading="lazy">'
            f'<b>{name}</b><span>{UI[lang]["more"]}</span></a>')


def product_page(p, imgs, cat, related, lang):
    u = UI[lang]
    name_raw = tr(p["name"], lang)
    name = html.escape(name_raw)
    short_vi = plain(p.get("short_description"), 400) or plain(p.get("description"), 300)
    short_txt = tr(short_vi, lang)
    meta_short = short_txt if len(short_txt) <= 120 else short_txt[:120].rsplit(" ", 1)[0] + "…"
    meta = u["p_meta"].format(name=name_raw, short=meta_short, phone=PHONE_SHOW)
    cname = html.escape(cat_name(cat, lang))
    gal = ""
    if imgs:
        gal = f'<img id="mainimg" src="{imgs[0]}" alt="{name}">'
        if len(imgs) > 1:
            gal += '<div class="thumbs">' + "".join(
                f'<img src="{x}" alt="{name} {u["img_alt"]} {i + 1}" onclick="document.getElementById(\'mainimg\').src=this.src">'
                for i, x in enumerate(imgs)) + "</div>"
    desc_html = tr_html(clean_html(p.get("description")), lang) or f"<p>{html.escape(short_txt)}</p>"
    ld = {"@context": "https://schema.org", "@type": "Product", "name": name_raw,
          "image": [SITE + x for x in imgs], "description": short_txt,
          "brand": {"@type": "Brand", "name": "Munich"}, "category": cat_name(cat, lang)}
    rel = "".join(card(r, ri, lang) for r, ri in related)
    anchor = slugify(cat)
    body = f"""<div class="crumb"><a href="{u["home"]}">{u["home_t"]}</a> › <a href="{path_of(lang)}">{u["prods_t"]}</a> › <a href="{path_of(lang)}#{anchor}">{cname}</a> › {name}</div>
<div class="grid">
<div class="gal">{gal}</div>
<div>
<a class="cat" href="{path_of(lang)}#{anchor}">{CAT_ICON.get(cat, "📦")} {cname}</a>
<h1>{name}</h1>
<div class="short">{html.escape(short_txt)}</div>
<div class="buy">
<div class="price">{u["price"]}</div>
<div class="btns"><a class="b-call" href="tel:{PHONE}">{u["call"]} {PHONE_SHOW}</a><a class="b-zalo" href="https://zalo.me/{PHONE}" target="_blank" rel="noopener">{u["zalo"]}</a></div>
<small>🚚 {u["delivery"]}<br>{u["genuine"]}</small>
</div>
</div>
</div>
<div class="desc"><h2>{u["info"]}</h2>
{desc_html}
<p class="src">{u["src"]}</p></div>
{f'<div class="rel"><h2>{u["same"]} {cname}</h2><div class="cards">{rel}</div></div>' if rel else ''}"""
    return page(lang, p["slug"], u["p_title"].format(name=name_raw), meta, body,
                f'<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>\n')


def index_page(groups, lang):
    u = UI[lang]
    nav = "".join(f'<a href="#{slugify(c)}">{CAT_ICON.get(c, "📦")} {html.escape(cat_name(c, lang))} ({len(items)})</a>'
                  for c, items in groups)
    secs = "".join(
        f'<div class="sec" id="{slugify(c)}"><h2>{CAT_ICON.get(c, "📦")} {html.escape(cat_name(c, lang))}</h2>'
        f'<div class="cards">{"".join(card(p, im, lang) for p, im in items)}</div></div>'
        for c, items in groups)
    n = sum(len(i) for _, i in groups)
    intro = u["i_intro"].format(company=html.escape(u["company"]), tel=f'<a href="tel:{PHONE}">{PHONE_SHOW}</a>')
    body = f"""<div class="crumb"><a href="{u["home"]}">{u["home_t"]}</a> › {u["prods_t"]}</div>
<h1>{u["i_h1"].format(n=n)}</h1>
<p>{intro}</p>
<div class="catnav">{nav}</div>
{secs}"""
    return page(lang, None, u["i_title"].format(n=n), u["i_meta"].format(n=n, phone=PHONE_SHOW), body)


def update_sitemap(slugs):
    path = os.path.join(ROOT, "sitemap.xml")
    if not os.path.exists(path):
        return
    s = open(path, encoding="utf-8").read()
    today = date.today().isoformat()
    rows = []
    for slug in [None] + list(slugs):
        alts = "".join(f'<xhtml:link rel="alternate" hreflang="{UI[l]["html"]}" href="{SITE}{path_of(l, slug)}"/>' for l in LANGS)
        for l in LANGS:
            rows.append(f"  <url><loc>{SITE}{path_of(l, slug)}</loc>{alts}<lastmod>{today}</lastmod>"
                        f"<changefreq>weekly</changefreq><priority>0.8</priority></url>\n")
    block = "<!-- SAN-PHAM-START -->\n" + "".join(rows) + "<!-- SAN-PHAM-END -->"
    if "<!-- SAN-PHAM-START -->" in s:
        s = re.sub(r"<!-- SAN-PHAM-START -->.*?<!-- SAN-PHAM-END -->", lambda m: block, s, flags=re.S)
    else:
        s = s.replace("</urlset>", block + "\n</urlset>")
    open(path, "w", encoding="utf-8").write(s)


def write_if_changed(dest, out):
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    old = open(dest, encoding="utf-8").read() if os.path.exists(dest) else None
    if old != out:
        open(dest, "w", encoding="utf-8").write(out)


def main():
    prods = [p for p in fetch_products() if p.get("slug") and p.get("name")]
    print(f"factory products: {len(prods)}")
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
    for lang in LANGS:
        out_dir = os.path.join(ROOT, path_of(lang).strip("/"))
        for p, imgs, cat in data:
            same = [(q, qi) for q, qi, qc in data if qc == cat and q["slug"] != p["slug"]][:8]
            write_if_changed(os.path.join(out_dir, p["slug"] + ".html"), product_page(p, imgs, cat, same, lang))
        write_if_changed(os.path.join(out_dir, "index.html"), index_page(groups, lang))
    update_sitemap([p["slug"] for p, _, _ in data])
    os.makedirs(os.path.dirname(MISSING_FILE), exist_ok=True)
    json.dump(sorted(MISSING), open(MISSING_FILE, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    print(f"pages: {len(data)} products x {len(LANGS)} languages, {len(groups)} groups; untranslated segments: {len(MISSING)}")


if __name__ == "__main__":
    main()
