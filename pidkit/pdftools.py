"""Looking inside a PDF before extraction, and getting one from the web."""
import re, urllib.request

TITLE_WORDS = re.compile(r"P\s*&\s*ID|(PIPING|PROCESS)\s*(&|AND)\s*INSTRUMENT", re.I)
NOT_A_DIAGRAM = re.compile(r"\b(LEGEND|ABBREVIATIONS?|SYMBOLS|DRAWING INDEX)\b", re.I)
OTHER_DISCIPLINE = re.compile(r"\b(ELECTRICAL|ONE-LINE|SITE PLAN|STANDARD DETAILS)\b", re.I)
BUBBLE_WORD = re.compile(r"^(?:[FLTPAWSDVZY][DF]?(?:[ITCEGSV]|IT|IC|CV|AH|AL|AHH|ALL|SH|SL|SHH|SLL)|HS)$")


def _title_text(page):
    """Text of the title block: right-hand strip and bottom strip, where the sheet says what it is."""
    import pymupdf
    W, H, m = page.rect.width, page.rect.height, page.rotation_matrix
    out = []
    for w in page.get_text("words"):
        r = pymupdf.Rect(w[:4]) * m                           # text comes unrotated; the sheet is read rotated
        if r.x0 > .8 * W or r.y0 > .85 * H:
            out.append(w[4])
    return " ".join(out)


def is_pid(page):
    """Is this page a P&ID diagram? True from its title block or from the number of instrument letters on it."""
    title = _title_text(page)
    if NOT_A_DIAGRAM.search(title):
        return False
    n = sum(bool(BUBBLE_WORD.match(w[4])) for w in page.get_text("words"))
    if TITLE_WORDS.search(title) and n >= 2:                 # checked first: P&ID notes often mention other trades
        return True
    return n >= 8 and not OTHER_DISCIPLINE.search(title)


def parse_pages(spec, count):
    """"2,4,6-8" -> [1, 3, 5, 6, 7] (zero-based, inside the document)."""
    out = []
    for part in spec.split(","):
        m = re.fullmatch(r"\s*(\d+)\s*(?:-\s*(\d+)\s*)?", part)
        if not m:
            raise ValueError(f"Bad page list '{spec}': use numbers and ranges such as 2,4,6-8")
        a, b = int(m[1]), int(m[2] or m[1])
        out += [p - 1 for p in range(a, b + 1) if 1 <= p <= count]
    return list(dict.fromkeys(out))


def inspect(path):
    """One row per page: what it is and which route it will take."""
    import pymupdf
    rows = []
    for i, page in enumerate(pymupdf.open(path), 1):
        words, paths = len(page.get_text("words")), len(page.get_drawings())
        outlined = not words and paths > 500
        route = "vector" if words and paths else "vector + OCR text" if outlined else "scan (OCR, tags only)"
        note = "text is drawn as lines" if outlined else ""
        rows.append(dict(page=i, width=round(page.rect.width), height=round(page.rect.height), words=words, paths=paths,
                         route=route, pid=is_pid(page) if words else None, note=note))
    return rows


def fetch(url, dest, max_mb=200, timeout=120):
    """Download one PDF over https. Refuses anything that is not a PDF, such as a login or robot-check page."""
    if not url.lower().startswith("https://"):
        raise ValueError("Only https:// addresses are fetched")
    req = urllib.request.Request(url, headers={"User-Agent": "pidkit (P&ID reader)"})
    limit = max_mb * 1024 * 1024
    with urllib.request.urlopen(req, timeout=timeout) as r:
        if not r.geturl().lower().startswith("https://"):
            raise ValueError("Redirected away from https; not fetched")
        data = r.read(limit + 1)
    if len(data) > limit:
        raise ValueError(f"File is larger than {max_mb} MB; raise --max-mb if that is expected")
    if not data.startswith(b"%PDF-"):
        raise ValueError("The address did not return a PDF (it may be a web page, login or robot check)")
    with open(dest, "wb") as f:
        f.write(data)
    return len(data)
