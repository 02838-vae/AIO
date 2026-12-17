#!/usr/bin/env python3
"""catalog.xlsx + pn_img/ -> partno/catalog.js + pn_thumb/ (anh nho cho the)
Cung xu ly anh_emr/ -> emr_img/ (trang Event Material Report).

Cai 1 lan:  pip install pillow openpyxl
Chay:       python build.py   (hoac bam dup chay_build.bat)
"""
import json, re, sys, time
from pathlib import Path

try:
    import openpyxl
    from PIL import Image, ImageOps
except ImportError:
    sys.exit("Thieu thu vien. Chay:  pip install pillow openpyxl")

HERE = Path(__file__).resolve().parent
EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}


def cell(v):
    return "" if v is None else re.sub(r"[ \t]+", " ", str(v)).strip()


def slug(t):
    return re.sub(r"[^A-Z0-9._-]+", "-", str(t).strip().upper()).strip("-")


def save(im, box, path, q):
    im = im.copy()
    im.thumbnail(box, Image.LANCZOS)
    path.parent.mkdir(parents=True, exist_ok=True)
    im.save(path, "JPEG" if path.suffix == ".jpg" else "WEBP", quality=q,
            **({"optimize": True} if path.suffix == ".jpg" else {"method": 6}))


def build_emr():
    src, out = HERE / "anh_emr", HERE / "emr_img"
    src.mkdir(exist_ok=True)
    keep, done = set(), 0
    for p in sorted(src.iterdir()):
        if p.suffix.lower() not in EXTS:
            continue
        name = slug(p.stem)
        keep.add(name)
        dst = out / f"{name}.webp"
        if dst.exists() and dst.stat().st_mtime >= p.stat().st_mtime:
            continue
        with Image.open(p) as im:
            save(ImageOps.exif_transpose(im).convert("RGB"), (1000, 750), dst, 82)
        done += 1
    if out.exists():
        for f in out.glob("*.webp"):
            if f.stem not in keep:
                f.unlink()
    print(f"[EMR] {len(keep)} anh ({done} moi/doi) -> emr_img/")


def norm_name(s):
    return re.sub(r"[\s/\\]+", "-", s).upper()


def build_catalog():
    xlsx = HERE / "catalog.xlsx"
    if not xlsx.exists():
        print("[CATALOG] Khong thay catalog.xlsx - bo qua"); return
    imgdir, thumbdir = HERE / "pn_img", HERE / "pn_thumb"
    imgdir.mkdir(exist_ok=True)
    files = {norm_name(p.stem): p for p in imgdir.iterdir() if p.suffix.lower() in EXTS}

    wb = openpyxl.load_workbook(xlsx, data_only=True)
    ws = wb["catalog"] if "catalog" in wb.sheetnames else wb.worksheets[0]
    head = [re.sub(r"[^a-z]", "", cell(c.value).lower()) for c in ws[1]]
    def col(*names):
        for n in names:
            if n in head: return head.index(n)
        return None
    ix = {"ac": col("ac"), "cat": col("category"), "item": col("item"),
          "sub": col("subitem"), "pn": col("partnumber", "pn"), "note": col("note", "ghichu")}
    if ix["ac"] is None or ix["pn"] is None:
        sys.exit("Dong 1 phai co cot: A/C, CATEGORY, ITEM, SUB-ITEM, PART NUMBER, NOTE")

    rows, warns, used = [], [], set()
    for n, r in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        g = lambda k: cell(r[ix[k]]) if ix[k] is not None and ix[k] < len(r) else ""
        ac, cat, item, sub, pn, note = (g(k) for k in ("ac", "cat", "item", "sub", "pn", "note"))
        if not any((ac, cat, item, sub, pn)):
            continue
        # nhieu P/N trong 1 o: cach nhau bang xuong dong hoac dau ;
        pns = [p.strip() for p in re.split(r"[\n;]+", str(r[ix["pn"]] or "")) if p.strip()] or [""]
        for p in pns:
            if p:
                if not ac or not cat:
                    warns.append(f"dong {n}: {p} thieu A/C hoac CATEGORY")
                if (ac, cat, item, sub, p) in used:
                    warns.append(f"dong {n}: trung {p} trong cung muc")
                used.add((ac, cat, item, sub, p))
            rows.append({"ac": ac, "cat": cat, "item": item, "sub": sub, "pn": p, "note": note})

    # anh nho cho the (pn_thumb/<ten>.jpg)
    missing, made = [], 0
    for p in sorted({x["pn"] for x in rows if x["pn"]}):
        src = files.get(norm_name(p))
        if not src:
            missing.append(p); continue
        dst = thumbdir / f"{src.stem}.jpg"
        if not dst.exists() or dst.stat().st_mtime < src.stat().st_mtime:
            with Image.open(src) as im:
                save(ImageOps.exif_transpose(im).convert("RGB"), (520, 390), dst, 80)
            made += 1
        if src.suffix != ".jpg":
            warns.append(f"anh {src.name}: nen dat duoi .jpg viet thuong")
    if thumbdir.exists():
        keep = {f.stem for f in files.values()}
        for f in thumbdir.glob("*.jpg"):
            if f.stem not in keep:
                f.unlink()

    out = HERE / "partno"; out.mkdir(exist_ok=True)
    data = {"updated": time.strftime("%d/%m/%Y %H:%M"), "rows": rows}
    (out / "catalog.js").write_text("window.PART_CATALOG=" + json.dumps(data, ensure_ascii=False, indent=1) + ";\n", encoding="utf-8")

    nparts = sum(1 for x in rows if x["pn"])
    print(f"[CATALOG] {nparts} part number, {nparts - len(missing)} co anh ({made} anh nho moi) -> partno/catalog.js")
    if missing:
        print(f"  CHUA CO ANH ({len(missing)}):", ", ".join(missing[:25]), "..." if len(missing) > 25 else "")
    unused = sorted(set(files) - {norm_name(x["pn"]) for x in rows if x["pn"]})
    if unused:
        print("  ANH KHONG KHOP P/N NAO:", ", ".join(unused[:25]))
    for w in warns:
        print("  CANH BAO:", w)


build_emr()
build_catalog()
