#!/usr/bin/env python3
"""Gắn nút liên hệ nổi (Gọi + Zalo) vào mọi bài blog vi/en/zh.

Chạy lại bao nhiêu lần cũng được: khối nằm giữa marker CONTACT-BAR
được thay mới, không bị nhân đôi. Chạy từ thư mục gốc website:
    python3 scripts/contact-bar.py
"""
import glob
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PHONE = "0378679633"
PHONE_SHOW = "0378.679.633"

LABELS = {
    "vi": ("Gọi ngay", "Chat Zalo", "Tư vấn miễn phí"),
    "en": ("Call now", "Zalo chat", "Free consultation"),
    "zh": ("立即致电", "Zalo 咨询", "免费咨询"),
}

START = "<!-- CONTACT-BAR-START -->"
END = "<!-- CONTACT-BAR-END -->"


def block(lang):
    call, zalo, hint = LABELS[lang]
    return f"""{START}
<style>
#thm-contact{{position:fixed;right:14px;bottom:18px;z-index:9990;display:flex;flex-direction:column;gap:10px;font:600 14px/1 Arial,sans-serif}}
#thm-contact a{{display:flex;align-items:center;gap:8px;padding:11px 15px;border-radius:30px;color:#fff;text-decoration:none;box-shadow:0 3px 12px rgba(0,0,0,.25)}}
#thm-contact .thm-call{{background:#e74c3c}}
#thm-contact .thm-zalo{{background:#0068ff}}
#thm-contact .thm-hint{{align-self:flex-end;background:#fff;color:#333;padding:6px 10px;border-radius:12px;font-weight:400;font-size:12px;box-shadow:0 2px 8px rgba(0,0,0,.15)}}
@media(max-width:600px){{#thm-contact{{right:10px;bottom:12px}}#thm-contact .thm-hint{{display:none}}#thm-contact a{{padding:10px 13px;font-size:13px}}}}
@media print{{#thm-contact{{display:none}}}}
</style>
<div id="thm-contact">
<span class="thm-hint">{hint}: {PHONE_SHOW}</span>
<a class="thm-zalo" href="https://zalo.me/{PHONE}" target="_blank" rel="noopener" aria-label="{zalo} {PHONE_SHOW}">💬 {zalo}</a>
<a class="thm-call" href="tel:{PHONE}" aria-label="{call} {PHONE_SHOW}">📞 {call}</a>
</div>
{END}"""


def apply(path, lang):
    try:
        with open(path, encoding="utf-8") as f:
            html = f.read()
    except UnicodeDecodeError:
        print(f"skip (not UTF-8): {os.path.relpath(path, ROOT)}")
        return False
    new_block = block(lang)
    if START in html and END in html:
        out = re.sub(re.escape(START) + r".*?" + re.escape(END), new_block, html, flags=re.S)
    elif "</body>" in html:
        out = html.replace("</body>", new_block + "\n</body>", 1)
    else:
        return False
    if out != html:
        with open(path, "w", encoding="utf-8") as f:
            f.write(out)
        return True
    return False


def main():
    changed = 0
    for lang, pattern in (("vi", "blog/*.html"), ("en", "en/blog/*.html"), ("zh", "zh/blog/*.html")):
        for path in sorted(glob.glob(os.path.join(ROOT, pattern))):
            if os.path.basename(path) == "index.html":
                continue
            if apply(path, lang):
                changed += 1
    print(f"contact-bar: updated {changed} file(s)")


if __name__ == "__main__":
    main()
