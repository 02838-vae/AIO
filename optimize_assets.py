#!/usr/bin/env python3
"""
Tối ưu ảnh + tạo img_manifest.json cho trang AIO.

Chạy:   pip install pillow
        python optimize_assets.py            # trong thư mục gốc repo (có index.html)
        python optimize_assets.py --extract  # lần đầu: tách ảnh nền phòng khách base64 ra room.webp

Kết quả:
  - pn_img/*.webp       ảnh đầy đủ, tối đa 1600px
  - pn_thumb/*.webp     ảnh nhỏ 360px (dùng cho lưới Part number)
  - ac_img, category_img, emr_img  tối đa 1000-1100px, WebP
  - img_manifest.json   danh sách ảnh THẬT + mã phiên bản (?v=) -> không còn request 404 dò tên
"""
import sys, re, json, hashlib
from pathlib import Path
from urllib.parse import quote
from PIL import Image, ImageOps

ROOT = Path(".").resolve()
SRC_EXT = {".jpg", ".jpeg", ".png", ".webp"}
RANK = {".webp": 3, ".jpg": 2, ".jpeg": 2, ".png": 1}

# thư mục: (cạnh dài tối đa, chất lượng)
DIRS = {
    "pn_img": (1600, 78),
    "ac_img": (1000, 78),
    "category_img": (1000, 78),
    "emr_img": (1100, 80),
}
THUMB = (360, 70)


def slug(s: str) -> str:
    s = re.sub(r"[^A-Z0-9._-]+", "-", s.strip().upper())
    return s.strip("-")


def to_webp(src: Path, dst: Path, maxw: int, q: int):
    if dst.exists() and dst != src and dst.stat().st_mtime >= src.stat().st_mtime:
        return
    im = ImageOps.exif_transpose(Image.open(src))
    if src == dst and im.width <= maxw:
        return  # webp có sẵn và đã đủ nhỏ
    if im.mode not in ("RGB", "RGBA"):
        im = im.convert("RGB")
    if im.width > maxw:
        im = im.resize((maxw, round(im.height * maxw / im.width)), Image.LANCZOS)
    tmp = dst.with_suffix(".tmp.webp")
    im.save(tmp, "WEBP", quality=q, method=6)
    tmp.replace(dst)


def build_manifest():
    out = {"dirs": {}}
    for d in list(DIRS) + ["pn_thumb"]:
        folder = ROOT / d
        entries, best = {}, {}
        if folder.is_dir():
            for f in sorted(folder.iterdir()):
                ext = f.suffix.lower()
                if ext not in SRC_EXT or f.name.endswith(".tmp.webp"):
                    continue
                key = slug(f.stem)
                if key in best and RANK[ext] <= best[key]:
                    continue
                best[key] = RANK[ext]
                h = hashlib.md5(f.read_bytes()).hexdigest()[:8]
                entries[key] = f"{quote(f.name)}?v={h}"
        out["dirs"][d] = entries
    cat = ROOT / "partno" / "catalog.js"
    if cat.exists():
        out["catalog"] = "partno/catalog.js?v=" + hashlib.md5(cat.read_bytes()).hexdigest()[:8]
    (ROOT / "img_manifest.json").write_text(
        json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("img_manifest.json:", {k: len(v) for k, v in out["dirs"].items()})


def extract_room_photo():
    """Tách ảnh base64 của #roomPhoto ra room.webp và thêm <link rel=preload>."""
    import base64
    p = ROOT / "index.html"
    html = p.read_text(encoding="utf-8")
    m = re.search(r'(id="roomPhoto"[^>]*?)src="data:image/webp;base64,([^"]+)"', html)
    if not m:
        print("Không thấy ảnh base64 #roomPhoto (có thể đã tách rồi).")
        return
    (ROOT / "room.webp").write_bytes(base64.b64decode(m.group(2)))
    (ROOT / "index.backup.html").write_text(html, encoding="utf-8")
    html = html.replace(m.group(0), m.group(1) + 'src="room.webp" fetchpriority="high" decoding="async"')
    if 'rel="preload" as="image"' not in html:
        html = html.replace(
            '<meta name="viewport" content="width=device-width, initial-scale=1.0" />',
            '<meta name="viewport" content="width=device-width, initial-scale=1.0" />\n'
            '  <link rel="preload" as="image" href="room.webp" fetchpriority="high" />', 1)
    p.write_text(html, encoding="utf-8")
    print("Đã tách room.webp (index.html cũ lưu ở index.backup.html)")


def main():
    if "--extract" in sys.argv:
        extract_room_photo()
    for d, (maxw, q) in DIRS.items():
        folder = ROOT / d
        if not folder.is_dir():
            continue
        for f in sorted(folder.iterdir()):
            if f.suffix.lower() not in SRC_EXT or f.name.endswith(".tmp.webp"):
                continue
            to_webp(f, folder / (f.stem + ".webp"), maxw, q)
            if d == "pn_img":
                (ROOT / "pn_thumb").mkdir(exist_ok=True)
                to_webp(f, ROOT / "pn_thumb" / (f.stem + ".webp"), *THUMB)
    build_manifest()
    print("Xong. Có thể xoá ảnh .jpg/.png gốc trong repo sau khi kiểm tra (giữ bản gốc ở nơi khác).")


if __name__ == "__main__":
    main()
