"""Geometry helpers shared by interpretation: spatial index, pipe width, bow-ties drawn as loose lines."""
import math
from collections import defaultdict


class Grid:
    """Buckets of segment indices, so "what is near this point" does not scan the whole sheet."""
    def __init__(self, segs, cell=25.0):
        self.cell, self.d = cell, defaultdict(list)
        for i, s in enumerate(segs):
            (x0, y0), (x1, y1) = s["p"], s["q"]
            n = int(math.dist(s["p"], s["q"]) // cell) + 1          # walk the segment: a long diagonal must not fill its whole box
            seen = set()
            for k in range(n):
                a, b = k / n, (k + 1) / n
                xs, ys = (x0 + (x1 - x0) * a, x0 + (x1 - x0) * b), (y0 + (y1 - y0) * a, y0 + (y1 - y0) * b)
                for cx in range(int(min(xs) // cell), int(max(xs) // cell) + 1):
                    for cy in range(int(min(ys) // cell), int(max(ys) // cell) + 1):
                        if (cx, cy) not in seen:
                            seen.add((cx, cy)); self.d[cx, cy].append(i)

    def near(self, p, r):
        """Indices of every segment that may lie within r of p, in ascending order."""
        c, out = self.cell, set()
        for cx in range(int((p[0] - r) // c), int((p[0] + r) // c) + 1):
            for cy in range(int((p[1] - r) // c), int((p[1] + r) // c) + 1):
                out.update(self.d.get((cx, cy), ()))
        return sorted(out)


def auto_pipe_width(segs, fallback, labels=(), reach=14):
    """Minimum pen width of a pipe. Line number labels say it best: the pen of the line each one sits beside.
    Without labels, take the heaviest pen that draws a real share of the sheet."""
    found, grid = [], Grid(segs)
    for t in labels:
        b = t["box"]; c = ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2); half = min(b[2] - b[0], b[3] - b[1]) / 2
        best = None
        for i in grid.near(c, reach + half):
            (x0, y0), (x1, y1) = segs[i]["p"], segs[i]["q"]
            L = math.dist(segs[i]["p"], segs[i]["q"])
            if L < 15 or segs[i]["dash"] or (abs(y1 - y0) > abs(x1 - x0)) != t["rot"]:
                continue
            k = max(0, min(1, ((c[0] - x0) * (x1 - x0) + (c[1] - y0) * (y1 - y0)) / (L * L)))
            d = math.dist(c, (x0 + k * (x1 - x0), y0 + k * (y1 - y0)))
            if d - half <= reach and (best is None or d < best[0]):
                best = (d, segs[i]["w"])
        if best:
            found.append(best[1])
    if found:
        return sorted(found)[len(found) // 5] * .95               # ignore the odd label that sits by a finer line
    total = defaultdict(float)
    for s in segs:
        L = math.dist(s["p"], s["q"])
        if L > 15 and not s["dash"]:
            total[round(s["w"], 2)] += L
    if not total:
        return fallback
    top = max(total.values())
    return max(w for w, v in total.items() if v >= .25 * top) * .95


def _joined(segs):
    """Diagonals drawn as two halves that carry straight on through their meeting point."""
    at = defaultdict(list)
    for s in segs:
        if abs(s["q"][0] - s["p"][0]) > 1 and abs(s["q"][1] - s["p"][1]) > 1:
            for a, b in (("p", "q"), ("q", "p")):
                at[round(s[a][0]), round(s[a][1])].append((s[a], s[b], s))
    out = []
    for L in at.values():
        if len(L) > 8:                                      # a hatch or a text glyph, not a valve centre
            continue
        for i, (p, a, s) in enumerate(L):
            for _, b, _ in L[i + 1:]:
                u, v = (a[0] - p[0], a[1] - p[1]), (b[0] - p[0], b[1] - p[1])
                n = math.hypot(*u) * math.hypot(*v)
                if n and (u[0] * v[0] + u[1] * v[1]) / n < -.98:
                    out.append(dict(s, p=a, q=b))
    return out


def loose_bowties(segs, lo, hi):
    """Valves drawn as separate lines: two diagonals that cross at their middles, closed by two parallel sides.
    Returns one 4-point polygon per valve."""
    short = [s for s in segs if not s["dash"] and lo * .3 <= math.dist(s["p"], s["q"]) <= hi * 1.5]
    cand = [s for s in short if math.dist(s["p"], s["q"]) >= lo * .8] + _joined(short)
    mid, ends = defaultdict(list), defaultdict(list)
    key = lambda p, k=1.5: (round(p[0] / k), round(p[1] / k))
    for s in cand:
        dx, dy = abs(s["q"][0] - s["p"][0]), abs(s["q"][1] - s["p"][1])
        if dx > 2 and dy > 2:
            mid[key(((s["p"][0] + s["q"][0]) / 2, (s["p"][1] + s["q"][1]) / 2))].append(s)
    for s in short:                                         # the closed sides of a valve can be half its length
        if not (abs(s["q"][0] - s["p"][0]) > 2 and abs(s["q"][1] - s["p"][1]) > 2):
            a, b = key(s["p"]), key(s["q"])
            ends[a, b].append(s); ends[b, a].append(s)

    def side(a, b):
        ka, kb = key(a), key(b)
        return any((ka[0] + i, ka[1] + j) != (kb[0] + m, kb[1] + n) and ((ka[0] + i, ka[1] + j), (kb[0] + m, kb[1] + n)) in ends
                   for i in (-1, 0, 1) for j in (-1, 0, 1) for m in (-1, 0, 1) for n in (-1, 0, 1))

    out = []
    for group in mid.values():
        for i, s in enumerate(group):
            for t in group[i + 1:]:
                pts = [s["p"], s["q"], t["p"], t["q"]]
                xs, ys = [p[0] for p in pts], [p[1] for p in pts]
                w, h = max(xs) - min(xs), max(ys) - min(ys)
                if not (lo <= max(w, h) <= hi and min(w, h) > 2):
                    continue
                corner = [(min(xs), min(ys)), (max(xs), min(ys)), (max(xs), max(ys)), (min(xs), max(ys))]
                if not all(any(math.dist(c, p) < 2 for p in pts) for c in corner):
                    continue
                a, b, c, d = corner
                order = [a, c, b, d] if side(a, d) and side(b, c) else [a, c, d, b] if side(a, b) and side(d, c) else None
                if order:                                  # corners in drawing order, so the outline crosses itself
                    out.append(dict(pts=order, w=s["w"], fill=False, rgb=s["rgb"]))
    return out


def triangle_bowties(polys, lo, hi):
    """Valves drawn as two equal triangles point to point, with or without a ball between the points."""
    tri = []
    for q in polys:
        P = q["pts"]
        if len(P) != 3:
            continue
        w = max(p[0] for p in P) - min(p[0] for p in P); h = max(p[1] for p in P) - min(p[1] for p in P)
        if lo / 2.5 <= max(w, h) <= hi / 1.5 and min(w, h) >= lo / 2.5:       # arrowheads are smaller than half a valve
            c = (sum(p[0] for p in P) / 3, sum(p[1] for p in P) / 3)
            for i in range(3):
                a, (b, d) = P[i], [P[j] for j in range(3) if j != i]
                m = ((b[0] + d[0]) / 2, (b[1] + d[1]) / 2)
                if abs(math.dist(a, b) - math.dist(a, d)) < .2 * math.dist(a, b):           # apex of an isosceles triangle
                    tri.append((a, m, math.dist(b, d), b, d, c, q))
    buckets = defaultdict(list)
    for t in tri:
        buckets[int(t[0][0] // hi), int(t[0][1] // hi)].append(t)
    out, used = [], set()
    for t in tri:
        a, m, base, b, d, c, q = t
        if id(q) in used:
            continue
        x, y = int(a[0] // hi), int(a[1] // hi)
        for u in (u for i in (-1, 0, 1) for j in (-1, 0, 1) for u in buckets.get((x + i, y + j), ())):
            a2, m2, base2, b2, d2, c2, q2 = u
            u1, u2 = (m[0] - a[0], m[1] - a[1]), (m2[0] - a2[0], m2[1] - a2[1])
            n = math.hypot(*u1) * math.hypot(*u2)
            if (q2 is not q and id(q2) not in used and n and abs(base - base2) < .2 * base and math.dist(a, a2) < .5 * base
                    and (u1[0] * u2[0] + u1[1] * u2[1]) / n < -.97 and lo <= math.dist(m, m2) <= hi):
                used |= {id(q), id(q2)}
                out.append(dict(pts=[b, d, b2 if math.dist(b, b2) > math.dist(b, d2) else d2, d2 if math.dist(b, b2) > math.dist(b, d2) else b2],
                                w=q["w"], fill=q["fill"], rgb=q["rgb"]))
                break
    return out
