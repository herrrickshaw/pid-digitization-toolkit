"""Stage 1. Read any source into the same neutral primitives.

seg    {p,q,w,dash,rgb}   poly {pts,w,fill,rgb}   circle {c,r,fill,rgb}   text {s,box,rot,conf}
Coordinates: points, origin top-left. Supported: vector PDF, DXF, scanned PDF / image (OCR, text only).
"""
import hashlib, math, os

MAX_PX = 10000   # OCR engine limit is 32767; larger only costs time

def sha(path):
    with open(path, "rb") as f: return hashlib.sha256(f.read()).hexdigest()

def _new(kind): return dict(kind=kind, segs=[], polys=[], circles=[], texts=[])

def _as_circle(pts):
    """CAD exports often explode circles into many short chords."""
    if len(pts) < 12: return None
    cx = sum(p[0] for p in pts) / len(pts); cy = sum(p[1] for p in pts) / len(pts)
    r = [math.dist(p, (cx, cy)) for p in pts]; m = sum(r) / len(r)
    return ((cx, cy), m) if m > 0 and max(abs(x - m) for x in r) < 0.06 * m else None

def _add_path(pg, pts, closed, w, dash, rgb, fill):
    pts = [tuple(map(float, p)) for p in pts]
    if closed or (len(pts) > 3 and math.dist(pts[0], pts[-1]) < 0.3):
        if math.dist(pts[0], pts[-1]) < 0.3: pts = pts[:-1]
        c = _as_circle(pts)
        if c: pg["circles"].append(dict(c=c[0], r=c[1], fill=fill, rgb=rgb))
        else: pg["polys"].append(dict(pts=pts, w=w, fill=fill, rgb=rgb))
    else:
        for p, q in zip(pts, pts[1:]):
            if math.dist(p, q) > 0.5: pg["segs"].append(dict(p=p, q=q, w=w, dash=dash, rgb=rgb))

def read_pdf(path, ocr=True):
    import pymupdf
    pages = []
    for page in pymupdf.open(path):
        pg = _new("pdf")
        for b in page.get_text("dict")["blocks"]:
            for ln in b.get("lines", []):
                s = "".join(x["text"] for x in ln["spans"]).strip()
                if s: pg["texts"].append(dict(s=s, box=tuple(ln["bbox"]), rot=abs(ln["dir"][1]) > .7, conf=1.0))
        for d in page.get_drawings():
            rgb = tuple(d.get("color") or d.get("fill") or (0, 0, 0)); w = d.get("width") or 0
            fill = d.get("fill") is not None; dash = (d.get("dashes") or "[] 0").strip() not in ("[] 0", "")
            its = d["items"]
            if its and all(i[0] == "c" for i in its):
                r = d["rect"]
                if abs(r.width - r.height) < 0.1 * max(r.width, 1):
                    pg["circles"].append(dict(c=((r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2), r=r.width / 2, fill=fill, rgb=rgb))
                continue
            chain = []
            for i in its:
                if i[0] == "re":
                    r = i[1]; _add_path(pg, [(r.x0, r.y0), (r.x1, r.y0), (r.x1, r.y1), (r.x0, r.y1)], True, w, dash, rgb, fill)
                elif i[0] == "qu":                        # any 4-corner closed shape, incl. valve bow-ties
                    q = i[1]; _add_path(pg, [q.ul, q.ll, q.lr, q.ur], True, w, dash, rgb, fill)
                elif i[0] == "l":
                    if chain and math.dist(chain[-1], i[1]) > 0.3:
                        _add_path(pg, chain, False, w, dash, rgb, fill); chain = []
                    chain = chain or [tuple(i[1])]; chain.append(tuple(i[2]))
            if len(chain) > 1: _add_path(pg, chain, bool(d.get("closePath")), w, dash, rgb, fill)
        if not pg["texts"] and ocr:                       # no text layer: treat as scan
            import numpy as np
            z = min(300 / 72, MAX_PX / max(page.rect.width, page.rect.height)); px = page.get_pixmap(matrix=pymupdf.Matrix(z, z), colorspace=pymupdf.csGRAY)
            pg = read_scan(np.frombuffer(px.samples, "uint8").reshape(px.h, px.stride)[:, :px.w], z)
        pages.append(pg)
    return pages

def read_scan(img, zoom=300 / 72):
    """OCR route. Gives TAGS ONLY, no pipe connectivity. Low confidence goes to the reviewer."""
    import cv2, pytesseract
    from collections import defaultdict
    pg = _new("scan"); rows = defaultdict(list)
    d = pytesseract.image_to_data(img, config="--psm 11", output_type=pytesseract.Output.DICT)
    for i, s in enumerate(d["text"]):
        if s.strip() and float(d["conf"][i]) >= 0:
            x, y, w, h = (d[k][i] / zoom for k in ("left", "top", "width", "height"))
            t = dict(s=s.strip().strip("|_—"), box=(x, y, x + w, y + h), rot=h > 2 * w, conf=float(d["conf"][i]) / 100)
            pg["texts"].append(t); rows[d["block_num"][i], d["par_num"][i], d["line_num"][i]].append(t)
    for R in rows.values():                               # whole text lines: title block, equipment data
        if len(R) > 1:
            pg["texts"].append(dict(s=" ".join(t["s"] for t in R), box=(R[0]["box"][0], min(t["box"][1] for t in R), R[-1]["box"][2], max(t["box"][3] for t in R)),
                                    rot=False, conf=min(t["conf"] for t in R), row=True))
    turned = pytesseract.image_to_data(cv2.rotate(img, cv2.ROTATE_90_CLOCKWISE), config="--psm 11", output_type=pytesseract.Output.DICT)
    for i, s in enumerate(turned["text"]):                # second pass for text that runs up the page
        if len(s.strip()) > 5 and any(c.isdigit() for c in s) and float(turned["conf"][i]) > 40:
            x, y, w, h = (turned[k][i] for k in ("left", "top", "width", "height")); H = img.shape[0]
            pg["texts"].append(dict(s=s.strip(), box=(y / zoom, (H - x - w) / zoom, (y + h) / zoom, (H - x) / zoom), rot=True, conf=float(turned["conf"][i]) / 100))
    # instrument bubbles: find circles, then OCR each one enlarged
    lo, hi = int(10 * zoom), int(17 * zoom)
    C = cv2.HoughCircles(cv2.GaussianBlur(img, (5, 5), 0), cv2.HOUGH_GRADIENT, 1.5, 2 * lo, param1=120, param2=60, minRadius=lo, maxRadius=hi)
    for x, y, r in (C[0].tolist() if C is not None else []):
        k = int(r * .8); y0, x0 = max(int(y) - k, 0), max(int(x) - k, 0); crop = img[y0:int(y) + k, x0:int(x) + k].copy()
        m = 255 * __import__("numpy").ones_like(crop); cv2.circle(m, (crop.shape[1] // 2, crop.shape[0] // 2), int(r * .86), 0, -1); crop[m > 0] = 255
        q = pytesseract.image_to_data(cv2.copyMakeBorder(cv2.resize(crop, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC), 30, 30, 30, 30, cv2.BORDER_CONSTANT, value=255), config="--psm 6", output_type=pytesseract.Output.DICT)
        w = [(t.strip(), float(c) / 100) for t, c in zip(q["text"], q["conf"]) if t.strip() and float(c) >= 0]
        if w: pg["circles"].append(dict(c=(x / zoom, y / zoom), r=r / zoom, fill=False, rgb=(0, 0, 0), words=w))
    return pg

def read_dxf(path):
    import ezdxf
    from ezdxf import bbox as bb
    doc = ezdxf.readfile(path); msp = doc.modelspace(); pg = _new("dxf")
    ext = bb.extents(msp, fast=True); H = float(ext.extmax.y) if ext.has_data else 0.0   # header extents are often stale
    pal = {1: (1, 0, 0), 5: (0, 0, 1)}
    def ents():
        for e in msp:
            if e.dxftype() == "INSERT":
                yield from e.virtual_entities(); yield from e.attribs
            else: yield e
    f = lambda p: (float(p[0]), H - float(p[1]))
    for e in ents():
        t = e.dxftype(); rgb = pal.get(e.dxf.get("color", 7), (0, 0, 0))
        w = max(e.dxf.get("lineweight", 25), 0) / 100 * 72 / 25.4
        dash = e.dxf.get("linetype", "BYLAYER").upper() not in ("BYLAYER", "CONTINUOUS", "BYBLOCK")
        fill = e.dxf.get("layer", "").upper() == "SOLIDFILL"
        if t == "LINE": _add_path(pg, [f(e.dxf.start), f(e.dxf.end)], False, w, dash, rgb, fill)
        elif t == "LWPOLYLINE": _add_path(pg, [f(p) for p in e.get_points("xy")], e.closed, w, dash, rgb, fill)
        elif t == "CIRCLE": pg["circles"].append(dict(c=f(e.dxf.center), r=float(e.dxf.radius), fill=fill, rgb=rgb))
        elif t in ("TEXT", "MTEXT", "ATTRIB"):
            s = (e.plain_text() if t == "MTEXT" else e.dxf.text).strip()
            if not s: continue
            rot = abs(e.dxf.get("rotation", 0)) % 180 == 90
            b = bb.extents([e])
            box = (b.extmin.x, H - b.extmax.y, b.extmax.x, H - b.extmin.y) if b.has_data else (*f(e.dxf.insert),) * 2
            pg["texts"].append(dict(s=s, box=box, rot=rot, conf=1.0))
    return [pg]

def read_any(path):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".pdf": return read_pdf(path)
    if ext == ".dxf": return read_dxf(path)
    if ext in (".png", ".jpg", ".jpeg", ".tif", ".tiff"):
        import cv2
        return [read_scan(cv2.imread(path, 0))]
    raise ValueError(f"Unsupported file type {ext} (convert DWG to DXF first)")
