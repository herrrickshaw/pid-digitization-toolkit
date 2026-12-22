"""Stage 1. Read any source into the same neutral primitives.

seg    {p,q,w,dash,rgb}   poly {pts,w,fill,rgb}   circle {c,r,fill,rgb}   text {s,box,rot,conf}
Coordinates: points, origin top-left. Supported: vector PDF, DXF, scanned PDF / image (OCR, text only).
"""
import hashlib, math, os

OUTLINED_MIN = 500    # this many shapes with no text means the lettering is drawn as strokes
MAX_PX = 4200    # longest side used for OCR; larger was slower and no more accurate on the tuning drawings

def sha(path):
    with open(path, "rb") as f: return hashlib.sha256(f.read()).hexdigest()

def _new(kind): return dict(kind=kind, size=None, segs=[], polys=[], circles=[], texts=[])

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

def _to_view(pg, page):
    """Move drawing primitives from the stored page frame into the frame the reader sees."""
    import pymupdf
    m = page.rotation_matrix
    pt = lambda p: tuple(pymupdf.Point(p) * m)
    for s in pg["segs"]: s["p"], s["q"] = pt(s["p"]), pt(s["q"])
    for q in pg["polys"]: q["pts"] = [pt(p) for p in q["pts"]]
    for c in pg["circles"]: c["c"] = pt(c["c"])

def _outlined(pg, page):
    """CAD exports often draw lettering as strokes: the pipes are exact but there is no text to read.
    Keep the vector shapes, take the words from OCR, and drop the little strokes that made up those words."""
    if page.rotation: _to_view(pg, page)
    pg["texts"] = read_scan(*_page_image(page))["texts"]
    boxes = [t["box"] for t in pg["texts"]]
    def lettering(pts):
        x0, y0 = min(p[0] for p in pts), min(p[1] for p in pts); x1, y1 = max(p[0] for p in pts), max(p[1] for p in pts)
        return any(x0 >= b[0] - 1 and y0 >= b[1] - 1 and x1 <= b[2] + 1 and y1 <= b[3] + 1 for b in boxes)
    pg["segs"] = [s for s in pg["segs"] if not lettering((s["p"], s["q"]))]
    pg["polys"] = [q for q in pg["polys"] if not lettering(q["pts"])]
    pg["circles"] = [c for c in pg["circles"] if not lettering(((c["c"][0] - c["r"], c["c"][1] - c["r"]), (c["c"][0] + c["r"], c["c"][1] + c["r"])))]
    pg["ocr_text"] = True

def _upright(pg, page):
    """CAD plots are often stored sideways with a rotate flag. Turn everything to the reader's view when that
    makes more of the text read left to right; leave it alone when the flag itself turns the drawing sideways."""
    if 2 * sum(t["rot"] for t in pg["texts"]) <= len(pg["texts"]): return
    import pymupdf
    def box(b):
        r = pymupdf.Rect(b) * page.rotation_matrix; r.normalize(); return tuple(r)
    for t in pg["texts"]: t["box"], t["rot"] = box(t["box"]), not t["rot"]
    _to_view(pg, page)
    pg["turned"] = page.rotation

def read_pdf(path, ocr=True, pages=None, pid_only=False):
    """pages: "2,4,6-8" (default all). pid_only: keep only pages that look like P&IDs."""
    import pymupdf
    from .pdftools import is_pid, parse_pages
    doc = pymupdf.open(path); out = []
    for n in (parse_pages(pages, len(doc)) if pages else range(len(doc))):
        page = doc[n]
        if pid_only and page.get_text("words") and not is_pid(page): continue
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
        if not pg["texts"] and ocr:                                      # no text layer
            if len(pg["segs"]) + len(pg["polys"]) > OUTLINED_MIN: _outlined(pg, page)
            else: pg = read_scan(*_page_image(page))                     # a real scan
        elif page.rotation in (90, 270): _upright(pg, page)
        pg["size"] = max(page.rect.width, page.rect.height); pg["page"] = n + 1 if len(doc) > 1 else None; out.append(pg)
    return out

def _page_image(page):
    """Grey image of a page and its pixels per point. Uses the embedded scan itself when one fills the page."""
    import cv2, numpy as np, pymupdf
    ims = page.get_images()
    if len(ims) == 1 and not page.rotation and not page.get_drawings():
        r = page.get_image_rects(ims[0][0])
        if len(r) == 1 and abs(r[0].width - page.rect.width) < 0.02 * page.rect.width and abs(r[0].height - page.rect.height) < 0.02 * page.rect.height:
            im = cv2.imdecode(np.frombuffer(page.parent.extract_image(ims[0][0])["image"], "uint8"), 0)
            if im is not None: return im, im.shape[1] / page.rect.width
    z = MAX_PX / max(page.rect.width, page.rect.height)
    px = page.get_pixmap(matrix=pymupdf.Matrix(z, z), colorspace=pymupdf.csGRAY)
    return np.frombuffer(px.samples, "uint8").reshape(px.h, px.stride)[:, :px.w].copy(), z

_ENGINE = None
def _engine():
    """Neural OCR that runs on this machine; no drawing leaves it. None if not installed."""
    global _ENGINE
    if _ENGINE is None:
        try:
            import logging
            from rapidocr import RapidOCR
            logging.getLogger("RapidOCR").setLevel(logging.ERROR)
            _ENGINE = RapidOCR(params={"Global.log_level": "critical", "Global.max_side_len": 4000,
                                       "EngineConfig.onnxruntime.intra_op_num_threads": int(os.environ.get("PIDKIT_THREADS", "-1"))})
        except ImportError: _ENGINE = False
    return _ENGINE or None

def read_scan(img, zoom=300 / 72):
    """OCR route. Gives TAGS ONLY, no pipe connectivity. Low confidence goes to the reviewer."""
    import cv2
    if _engine() is None: return _read_scan_tesseract(img, zoom)
    k = min(1.0, MAX_PX / max(img.shape))
    if k < 1: img = cv2.resize(img, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
    zoom *= k; pg = _new("scan"); items = _ocr_tiles(img); pt = lambda b: tuple(v / zoom for v in b)
    for s, c, b in items: pg["texts"].append(dict(s=s, box=pt(b), rot=b[3] - b[1] > 1.5 * (b[2] - b[0]), conf=c))
    for (x, y), r, words in _bubbles(img, items): pg["circles"].append(dict(c=(x / zoom, y / zoom), r=r / zoom, fill=False, rgb=(0, 0, 0), words=words))
    return pg

def _ocr_tiles(img, T=1600, ov=450):
    """OCR in overlapping tiles. Text cut by an inner tile edge is dropped; the neighbour tile holds it whole,
    provided the overlap is wider than the longest tag."""
    import cv2
    H, W = img.shape; out = []
    def starts(n): return [0] if n <= T else [*range(0, n - T, T - ov), n - T]
    for y in starts(H):
        for x in starts(W):
            t = img[y:y + T, x:x + T]
            if (t < 140).mean() < .0005: continue
            r = _engine()(cv2.cvtColor(t, cv2.COLOR_GRAY2BGR), use_det=True, use_cls=False, use_rec=True)   # the upside-down classifier turned 002 into 200
            if r.boxes is None: continue
            for q, s, c in zip(r.boxes, r.txts, r.scores):
                (x0, y0), (x1, y1) = q.min(0), q.max(0); h, w = t.shape
                if (x and x0 < 3) or (y and y0 < 3) or (x + w < W and x1 > w - 3) or (y + h < H and y1 > h - 3): continue
                if y1 - y0 > 1.5 * (x1 - x0):             # vertical text: read it both ways up, keep the clearer one
                    c0 = cv2.cvtColor(t[max(int(y0), 0):int(y1) + 1, max(int(x0), 0):int(x1) + 1], cv2.COLOR_GRAY2BGR); s, c = "", 0.0
                    for turn in (cv2.ROTATE_90_CLOCKWISE, cv2.ROTATE_90_COUNTERCLOCKWISE):
                        z = _engine()(cv2.rotate(c0, turn), use_det=False, use_cls=False, use_rec=True)
                        if z.txts and z.scores[0] > c: s, c = z.txts[0], z.scores[0]
                if s.strip(): out.append((s.strip(), float(c), (float(x0 + x), float(y0 + y), float(x1 + x), float(y1 + y))))
    out.sort(key=lambda o: -o[1]); keep = []
    for o in out:                                         # same text seen from two tiles
        a = o[2]; area = max((a[2] - a[0]) * (a[3] - a[1]), 1)
        if not any(max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1])) > .5 * min(area, (b[2] - b[0]) * (b[3] - b[1])) for _, _, b in keep): keep.append(o)
    return keep

def _bubbles(img, items):
    """Instrument bubble = letters above a number, with a circle drawn around the pair."""
    import re, cv2, numpy as np
    dark = cv2.dilate((img < 150).astype("uint8"), np.ones((3, 3), "uint8")); H, W = img.shape; out = []
    ang = np.linspace(0, 2 * np.pi, 60, endpoint=False); ca, sa = np.cos(ang), np.sin(ang)
    fn = [i for i in items if re.fullmatch(r"[A-Z]{2,5}", i[0])]; num = [i for i in items if re.fullmatch(r"\d[\dA-Za-z\-/.]*", i[0])]; used = set()
    pairs = []
    for i, f in enumerate(fn):
        a = f[2]; h = a[3] - a[1]; cx = (a[0] + a[2]) / 2
        for j, n in enumerate(num):
            gap = n[2][1] - a[3]; dx = abs((n[2][0] + n[2][2]) / 2 - cx)
            if -.5 * h < gap < 1.2 * h and dx < .9 * h: pairs.append((abs(gap) + dx, i, j))
    seen = set()
    for _, i, j in sorted(pairs):                         # closest pairs first, each text used once
        if i in seen or j in used: continue
        f, n = fn[i], num[j]; a, b = f[2], n[2]; h = a[3] - a[1]; cx = (a[0] + a[2]) / 2
        my = (a[1] + b[3]) / 2; mx = (cx + (b[0] + b[2]) / 2) / 2; ring = (0, 0, 0, 0)
        for r in np.arange(1.0 * h, 3.6 * h, max(h * .05, .5)):
            for dy in np.arange(-.8, .81, .2) * h:
                for dx in np.arange(-.4, .41, .2) * h:
                    X, Y = np.rint(mx + dx + r * ca).astype(int), np.rint(my + dy + r * sa).astype(int); ok = (X >= 0) & (X < W) & (Y >= 0) & (Y < H)
                    v = dark[Y[ok], X[ok]].sum() / 60
                    if v > ring[0]: ring = (v, mx + dx, my + dy, r)
        if ring[0] < .72: continue
        _, x, y, r = ring
        if np.hypot(cx - x, (a[1] + a[3]) / 2 - y) > .9 * r: continue   # letters outside the circle are a caption
        used.add(j); seen.add(i)
        out.append(((float(x), float(y)), float(r), [(f[0], f[1]), (n[0], n[1])]))
    return out

def _read_scan_tesseract(img, zoom):
    """Fallback when rapidocr is not installed. Weak on real drawings."""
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

def read_any(path, pages=None, pid_only=False):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".pdf": return read_pdf(path, pages=pages, pid_only=pid_only)
    if ext == ".dxf": return read_dxf(path)
    if ext in (".png", ".jpg", ".jpeg", ".tif", ".tiff"):
        import cv2
        im = cv2.imread(path, 0)
        if im is None: raise ValueError("Image could not be read")
        return [read_scan(im, max(im.shape) / 1190)]       # assume A3 so sizes are comparable
    raise ValueError(f"Unsupported file type {ext} (convert DWG to DXF first)")
