#!/usr/bin/env python3
"""catalog.xlsx + anh nguon -> du lieu va anh WebP toi uu cho trang AIO

  pn_img/        (nguon, ban tu them)  ->  pn_web/ (anh lon 1600px) + pn_thumb/ (anh the 520x390)
  anh_emr/       (nguon, ban tu them)  ->  emr_img/ (trang Event Material Report)
  ac_img/        (nguon, anh nen nut A/C)       ->  ac_web/
  category_img/  (nguon, anh nen nut Category)  ->  category_web/
  catalog.xlsx                          ->  partno/catalog.js
  tat ca                                ->  img_manifest.json (danh sach anh that + ma phien ban ?v=)

Cai 1 lan:  pip install pillow openpyxl
Chay:       python build.py   (hoac bam dup chay_build.bat)

Anh chi duoc chuyen lai khi file nguon doi (luu dau van tay trong .build_cache.json),
nen cac lan build sau rat nhanh va khong tao commit thua.
"""
import hashlib, json, re, sys, time
from pathlib import Path
from urllib.parse import quote

try:
    import openpyxl
    from PIL import Image, ImageOps
except ImportError:
    sys.exit("Thieu thu vien. Chay:  pip install pillow openpyxl")

HERE = Path(__file__).resolve().parent
EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}
CACHE_FILE = HERE / ".build_cache.json"
MANIFEST_DIRS = ["pn_web", "pn_thumb", "ac_web", "category_web", "emr_img"]

try:
    cache = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
except Exception:
    cache = {}
new_cache = {}


def cell(v):
    return "" if v is None else re.sub(r"[ \t]+", " ", str(v)).strip()


def slug(t):
    # PHAI giong slugKey() trong index.html
    return re.sub(r"[^A-Z0-9._-]+", "-", str(t).strip().upper()).strip("-")


def normalize_pn(p):
    """Excel hay luu P/N so nguyen thanh 892480.0 -> bo duoi .0"""
    p = p.strip()
    return re.sub(r"\.0+$", "", p) if re.fullmatch(r"\d+\.0+", p) else p


def md5(path):
    return hashlib.md5(path.read_bytes()).hexdigest()


def convert(src, src_hash, dst, box, q):
    """Chuyen anh sang WebP (khong phong to). Bo qua neu nguon + thong so khong doi."""
    key = f"{src_hash}|{box[0]}x{box[1]}|q{q}"
    rel = dst.relative_to(HERE).as_posix()
    new_cache[rel] = key
    if dst.exists() and cache.get(rel) == key:
        return False
    with Image.open(src) as im:
        im = ImageOps.exif_transpose(im)
        alpha = im.mode in ("RGBA", "LA", "PA") or "transparency" in im.info
        im = im.convert("RGBA" if alpha else "RGB")
        im.thumbnail(box, Image.LANCZOS)
        dst.parent.mkdir(parents=True, exist_ok=True)
        im.save(dst, "WEBP", quality=q, method=6)
    return True


def sync(src_dir, targets, label):
    """targets: [(thu muc dich, (rong, cao), chat luong)]. Tra ve {ten_slug: file nguon}."""
    src_dir.mkdir(exist_ok=True)
    files, dup = {}, []
    for p in sorted(src_dir.iterdir()):
        if p.suffix.lower() not in EXTS:
            continue
        k = slug(p.stem)
        if not k:
            continue
        if k in files:
            dup.append(f"{p.name} (trung ten voi {files[k].name}, bo qua)")
            continue
        files[k] = p
    done = 0
    for k, p in files.items():
        h = md5(p)
        for out, box, q in targets:
            if convert(p, h, out / f"{k}.webp", box, q):
                done += 1
    for out, _, _ in targets:  # don anh thua (ke ca thumb .jpg cu)
        if out.exists():
            for f in out.iterdir():
                if f.suffix.lower() in EXTS and not (f.suffix.lower() == ".webp" and f.stem in files):
                    f.unlink()
    print(f"[{label}] {len(files)} anh ({done} file moi/doi)")
    for d in dup:
        print("  CANH BAO:", d)
    return files


def build_emr():
    sync(HERE / "anh_emr", [(HERE / "emr_img", (1000, 750), 80)], "EMR")


def build_extra():
    for s, o in (("ac_img", "ac_web"), ("category_img", "category_web")):
        if (HERE / s).is_dir():
            sync(HERE / s, [(HERE / o, (1000, 750), 78)], s)


def build_catalog():
    xlsx = HERE / "catalog.xlsx"
    if not xlsx.exists():
        print("[CATALOG] Khong thay catalog.xlsx - bo qua"); return

    files = sync(HERE / "pn_img",
                 [(HERE / "pn_web", (1600, 1200), 78), (HERE / "pn_thumb", (520, 390), 74)], "PN IMG")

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
        pns = [normalize_pn(p) for p in re.split(r"[\n;]+", str(r[ix["pn"]] or "")) if p.strip()] or [""]
        for p in pns:
            if p:
                if not ac or not cat:
                    warns.append(f"dong {n}: {p} thieu A/C hoac CATEGORY")
                if (ac, cat, item, sub, p) in used:
                    warns.append(f"dong {n}: trung {p} trong cung muc")
                used.add((ac, cat, item, sub, p))
            rows.append({"ac": ac, "cat": cat, "item": item, "sub": sub, "pn": p, "note": note})

    pn_all = {x["pn"] for x in rows if x["pn"]}
    missing = sorted(p for p in pn_all if slug(p) not in files)

    # Chi ghi lai catalog.js khi noi dung doi -> giu ma phien ban, trinh duyet khong phai tai lai
    target = HERE / "partno" / "catalog.js"
    target.parent.mkdir(exist_ok=True)
    updated = time.strftime("%d/%m/%Y %H:%M")
    if target.exists():
        try:
            txt = target.read_text(encoding="utf-8")
            old = json.loads(txt[len("window.PART_CATALOG="):].strip().rstrip(";"))
            if old.get("rows") == rows:
                updated = old.get("updated", updated)
        except Exception:
            pass
    text = "window.PART_CATALOG=" + json.dumps({"updated": updated, "rows": rows}, ensure_ascii=False, indent=1) + ";\n"
    if not target.exists() or target.read_text(encoding="utf-8") != text:
        target.write_text(text, encoding="utf-8")

    print(f"[CATALOG] {len(pn_all)} part number, {len(pn_all) - len(missing)} co anh -> partno/catalog.js")
    if missing:
        print(f"  CHUA CO ANH ({len(missing)}):", ", ".join(missing[:25]), "..." if len(missing) > 25 else "")
    unused = sorted(set(files) - {slug(p) for p in pn_all})
    if unused:
        print("  ANH KHONG KHOP P/N NAO:", ", ".join(unused[:25]))
    for w in warns:
        print("  CANH BAO:", w)


def build_manifest():
    dirs = {}
    for d in MANIFEST_DIRS:
        ent, folder = {}, HERE / d
        if folder.is_dir():
            for f in sorted(folder.glob("*.webp")):
                ent[slug(f.stem)] = quote(f.name) + "?v=" + md5(f)[:8]
        dirs[d] = ent
    out = {"dirs": dirs}
    cat = HERE / "partno" / "catalog.js"
    if cat.exists():
        out["catalog"] = "partno/catalog.js?v=" + md5(cat)[:8]
    text = json.dumps(out, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    mf = HERE / "img_manifest.json"
    if not mf.exists() or mf.read_text(encoding="utf-8") != text:
        mf.write_text(text, encoding="utf-8")
    print("[MANIFEST]", ", ".join(f"{k}={len(v)}" for k, v in dirs.items()), "-> img_manifest.json")


def save_cache():
    text = json.dumps(new_cache, indent=0, sort_keys=True)
    if not CACHE_FILE.exists() or CACHE_FILE.read_text(encoding="utf-8") != text:
        CACHE_FILE.write_text(text, encoding="utf-8")


build_emr()
build_catalog()
build_extra()
build_manifest()
save_cache()
