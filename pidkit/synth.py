"""Test drawing generator with known answers and planted errors. Invented plant, not real data."""
import csv, json, os, random
BLACK, BLUE, RED = (0, 0, 0), (0, 0, 1), (1, 0, 0)

class Pdf:
    def __init__(s, W, H):
        import pymupdf; s.m = pymupdf; s.d = pymupdf.open(); s.p = s.d.new_page(width=W, height=H)
    def line(s, a, b, w, c=BLACK, dash=False): s.p.draw_line(a, b, color=c, width=w, dashes="[4 3] 0" if dash else None)
    def poly(s, P, c=BLACK, fill=False): sh = s.p.new_shape(); sh.draw_polyline(list(P) + [P[0]]); sh.finish(color=c, fill=c if fill else None, width=.8); sh.commit()
    def circle(s, x, y, r, c=BLACK, fill=False): s.p.draw_circle((x, y), r, color=c, fill=c if fill else None, width=.8)
    def text(s, x, y, t, sz=6.5, center=True, rot=0):
        w = s.m.get_text_length(t, "helv", sz)
        if rot: s.p.insert_text((x, y + w / 2), t, fontsize=sz, rotate=90)
        else: s.p.insert_text((x - w / 2 if center else x, y), t, fontsize=sz)
    def save(s, path, scan=False):
        if scan:
            px = s.p.get_pixmap(dpi=300, colorspace=s.m.csGRAY); d = s.m.open(); p = d.new_page(width=s.p.rect.width, height=s.p.rect.height); p.insert_image(p.rect, pixmap=px); d.save(path + ".pdf", deflate=True)
        else: s.d.save(path + ".pdf", deflate=True)

class Messy(Pdf):
    """Imitates poor CAD exports: circles as short chords, pipes in fragments, ends that miss by up to 0.8 pt."""
    def __init__(s, W, H): super().__init__(W, H); s.r = random.Random(1)
    def line(s, a, b, w, c=BLACK, dash=False):
        z = lambda p: (p[0] + s.r.uniform(-.8, .8), p[1] + s.r.uniform(-.8, .8)); a, b = z(a), z(b); L = ((a[0]-b[0])**2 + (a[1]-b[1])**2) ** .5; n = 1 if dash else max(1, int(L // 60))
        P = [(a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n) for k in range(n + 1)]
        for p, q in zip(P, P[1:]): super().line(p, q, w, c, dash)
    def circle(s, x, y, r, c=BLACK, fill=False):
        import math; super().poly([(x + r * math.cos(k * math.pi / 14), y + r * math.sin(k * math.pi / 14)) for k in range(28)], c, fill)

class Dxf:
    def __init__(s, W, H):
        import ezdxf; s.H = H; s.d = ezdxf.new(setup=True); s.d.header["$EXTMAX"] = (W, H, 0); s.d.layers.add("SOLIDFILL"); s.m = s.d.modelspace()
    def a(s, c, w=.8, fill=False, dash=False):
        lw = min([13, 18, 25, 35, 50, 53, 70], key=lambda z: abs(z - w * 25.4 / 72 * 100)); return dict(color={BLACK: 7, BLUE: 5, RED: 1}[c], lineweight=lw, layer="SOLIDFILL" if fill else "0", linetype="DASHED" if dash else "CONTINUOUS")
    def f(s, p): return (p[0], s.H - p[1])
    def line(s, a, b, w, c=BLACK, dash=False): s.m.add_line(s.f(a), s.f(b), dxfattribs=s.a(c, w, dash=dash))
    def poly(s, P, c=BLACK, fill=False): s.m.add_lwpolyline([s.f(p) for p in P], close=True, dxfattribs=s.a(c, fill=fill))
    def circle(s, x, y, r, c=BLACK, fill=False): s.m.add_circle(s.f((x, y)), r, dxfattribs=s.a(c, fill=fill))
    def text(s, x, y, t, sz=6.5, center=True, rot=0):
        from ezdxf.enums import TextEntityAlignment as A
        e = s.m.add_text(t, height=sz * .72, rotation=90 if rot else 0)
        e.set_placement(s.f((x, y)), align=(A.CENTER if rot or center else A.LEFT))
    def save(s, path, scan=False): s.d.saveas(path + ".dxf")

def sheet(C, i, n, rnd, bad, T, reg):
    a = str(10 + i); D = f"P&ID-{a}10"; dw = lambda k: f"P&ID-{10 + k}10"; j = lambda s=6: rnd.randint(-s, s)
    ln = lambda k, sz, fl="HC", sp="A1A", ins="N": f'{sz}"-{fl}-{a}{k:02d}-{sp}-{ins}'
    prev = f'8"-HC-{10 + i - 1}06-A1A-H'
    L = {1: prev if i else ln(0, "10", ins="H"), 2: ln(2, "10", ins="H"), 3: ln(3, "10", ins="H"), 4: ln(4, "6", ins="H"), 5: ln(5, "6", ins="H"), 6: ln(6, "8", ins="H"), 7: ln(7, "3"), 8: ln(8, "4", "FL"), 9: ln(9, "2", "DR"), 10: ln(10, "4", ins="PP")}
    E = lambda code, item, d=D: T["errors"].append([code, d, item])
    if "L03" in bad and i: L[1] = prev.replace('8"', '6"'); E("L03", L[1]); E("O01", L[1]); E("O01", prev, dw(i - 1))
    if "L04" in bad: L[5] = L[5].replace("A1A", "Z9Z"); E("L04", L[5])
    if "L05" in bad: L[9] = L[9].replace("A1A", "B1A"); E("L05", L[9])
    if "L07" in bad: L[10] = L[10].replace('4"', '12"'); E("L07", L[10])
    if "L01" in bad: L[3] = None; E("L01", "(no number)")
    pipe = lambda P, c=BLACK: [C.line(p, q, 1.5, c) for p, q in zip(P, P[1:])]
    def label(k, x, y, rot=0):
        if L[k]: C.text(x, y, L[k], 6.5, rot=rot)
    def arrow(x, y, d, c=BLACK): C.poly({"r": [(x + 4, y), (x - 4, y - 2.5), (x - 4, y + 2.5)], "u": [(x, y - 4), (x - 2.5, y + 4), (x + 2.5, y + 4)], "d": [(x, y + 4), (x - 2.5, y - 4), (x + 2.5, y - 4)]}[d], c, True)
    def valve(x, y, tag, k, v=False, c=BLACK, true=None):
        C.poly([(x - 5, y - 7), (x + 5, y + 7), (x - 5, y + 7), (x + 5, y - 7)] if v else [(x - 7, y - 5), (x + 7, y + 5), (x + 7, y - 5), (x - 7, y + 5)], c)
        if tag: C.text(x + (24 if v else 0), y + (2 if v else 14), tag, 5.5)
        T["valves"].append([D, tag, L[k] if k else None])
    def bub(x, y, fn, no, c=BLACK): C.circle(x, y, 14, c); C.text(x, y - 1.5, fn, 6.5); C.text(x, y + 7, no, 6.5); T["instruments"].append([D, f"{fn}-{no}"])
    sig = lambda *P: [C.line(p, q, .6, BLACK, True) for p, q in zip(P, P[1:])]; tap = lambda *P: [C.line(p, q, .6) for p, q in zip(P, P[1:])]
    def opc(x, y, d, ref, k, left=False):
        C.poly([(x, y - 9), (x + 55, y - 9), (x + 65, y), (x + 55, y + 9), (x, y + 9)]); C.text(x + 28, y + 2, f"{d} {ref}", 6)
    g = lambda q, z: (q[0], q[1] - 7, q[0], q[1] + 7) if z else (q[0] - 7, q[1], q[0] + 7, q[1])
    def hpipe(x0, y, x1, xs, c=BLACK):                      # horizontal pipe broken at in-line symbols
        x = x0
        for q in sorted(xs): C.line((x, y), (q - 7, y), 1.5, c); x = q + 7
        C.line((x, y), (x1, y), 1.5, c)
    def vpipe(x, y0, y1, ys, c=BLACK):
        y = y0; s = 1 if y1 > y0 else -1
        for q in sorted(ys, reverse=s < 0): C.line((x, y), (x, q - 7 * s), 1.5, c); y = q + 7 * s
        C.line((x, y), (x, y1), 1.5, c)
    V, PA, PB, EX, STR, TP, I1, I2 = f"V-{a}01", f"P-{a}01A", f"P-{a}01B", f"E-{a}01", f"STR-{a}01", f"TP-{a}01", f"I-{a}01", f"I-{a}02"
    # equipment
    C.poly([(260, 150), (330, 150), (330, 330), (260, 330)]); C.text(295, 235, V, 8); C.circle(470, 560, 22); C.text(470, 562, PA, 7); C.circle(470, 680, 22); C.text(470, 682, PB, 7); C.poly([(740, 378), (820, 378), (820, 422), (740, 422)]); C.text(780, 403, EX, 8)
    T["equipment"] += [[D, t] for t in (V, PA, PB, EX)]
    # 1 feed
    x1, x2 = 165 + j(), 200; hpipe(130, 200, 260, [x1, x2]); opc(65, 200, "FROM", dw(i - 1) if i else "B.L.", 1); arrow(236, 200, "r"); label(1, 162, 189); valve(x1, 200, f"HV-{a}01", 1); valve(x2, 200, f"XV-{a}01", 1)
    # 2 suction A, 3 suction B
    xv = 325 + j(3); has = i % 4 != 3; vpipe(295, 330, 560, []); xs = [385 + j()] + ([420 + j(3)] if has else []); C.line((295, 560), (350, 560), 1.5); hpipe(350, 560, 448, xs); label(2, 335, 551); arrow(295, 450, "d"); valve(xs[0], 560, f"HV-{a}02", 2)
    if has:
        x = xs[1]; C.poly([(x - 7, 553), (x + 7, 553), (x + 7, 567), (x - 7, 567)]); C.text(x, 580, STR, 5.5); T["specialties"].append([D, STR])
    C.line((350, 560), (350, 680), 1.5); x3 = 415 + j(); hpipe(350, 680, 448, [x3]); label(3, 390, 671); arrow(350, 620, "d"); valve(x3, 680, None if "V01" in bad else f"HV-{a}03", 3)
    if "V01" in bad: E("V01", "(untagged)")
    # 4 discharge A, 5 discharge B
    LV = f"LV-{a}01"; yv = 480 + j(); hpipe(492, 560, 600, [560]); hpipe(600, 560, 700, [635]); vpipe(700, 560, 400, [yv]); C.line((700, 400), (740, 400), 1.5); label(4, 655, 551); arrow(610, 560, "r"); valve(560, 560, f"NRV-{a}01", 4); valve(635, 560, f"HV-{a}04", 4); valve(700, yv, LV, 4, True)
    dup = f"HV-{a}04" if "V02" in bad else f"HV-{a}05"
    if "V02" in bad: E("V02", dup)
    hpipe(492, 680, 600, [580]); vpipe(600, 680, 560, [625]); label(5, 535, 671); arrow(600, 650, "u"); valve(580, 680, f"NRV-{a}02", 5); valve(600, 625, dup, 5, True)
    # 6 product
    FV = f"FV-{a}02"; tie = i % 2 == 0; dem = i % 3 != 2 or "D01" in bad or "L05" in bad; tie = tie or bool({"T01", "L07"} & set(bad)); pts = [820] + ([890] if dem else []) + ([960] if tie else []) + [1060]; vs = [1000, 1035]
    for p, q in zip(pts, pts[1:]): hpipe(p, 400, q, [v for v in vs if p < v < q])
    label(6, 855, 412); arrow(872, 400, "r"); valve(1000, 400, FV, 6); valve(1035, 400, f"HV-{a}06", 6); opc(1060, 400, "TO", dw(i + 1) if i < n - 1 else "B.L.", 6)
    # 7, 8 relief
    vpipe(295, 150, 90, []); hpipe(295, 90, 393, []); valve(400, 90, f"PSV-{a}01", None); T["valves"][-1][2] = L[7]; hpipe(407, 90, 520, []); label(7, 342, 81); label(8, 465, 81); arrow(330, 90, "r"); arrow(440, 90, "r"); opc(520, 90, "TO", "FLARE", 8)
    # 9 demolition, 10 new
    if dem:
        yd = 480 + j(); vpipe(890, 400, 620, [yd], RED); label(9, 883, 555, 1); valve(890, yd, f"HV-{a}07", 9, True, RED); C.text(915, 610, "NOTE 1" if "D01" in bad else "DEMOLISH", 7); arrow(890, 520, "d", RED)
        if "D01" in bad: E("D01", L[9])
    if tie:
        vpipe(960, 400, 640, [520], BLUE); C.line((960, 640), (1060, 640), 1.5, BLUE); label(10, 1010, 631); arrow(960, 580, "d", BLUE); valve(960, 520, f"HV-{a}08", 10, True, BLUE); opc(1060, 640, "TO", "B.L.", 10)
        if "T01" in bad: E("T01", L[10])
        else: C.circle(960, 400, 2.8, BLUE, True); C.text(960, 391, TP, 5.5); T["tieins"].append([D, TP, L[6], L[10]])
    # loops
    bub(380, 240, "LT", a + "01"); tap((330, 240), (366, 240)); bub(470, 240, "LIC", a + "01"); sig((394, 240), (456, 240)); sig((484, 240), (640, 240), (640, yv), (695, yv)); T["loops"].append([f"L-{a}01", f"LT-{a}01", LV])
    bub(860, 340, "FT", a + "02"); tap((860, 354), (860, 400)); bub(860, 270, "FIC", a + "02"); sig((860, 326), (860, 284))
    if "I03" in bad: E("I03", f"F-{a}02"); T["loops"].append([f"F-{a}02", f"FT-{a}02", ""])
    else: sig((874, 270), (1000, 270), (1000, 395)); T["loops"].append([f"F-{a}02", f"FT-{a}02", FV])
    bub(670, 610, "PI", a + "05"); tap((670, 596), (670, 560)); bub(930, 340, "TI", a + "06"); tap((930, 354), (930, 400))
    # trips
    dia = lambda x, y, t: (C.poly([(x, y - 14), (x + 14, y), (x, y + 14), (x - 14, y)]), C.text(x, y + 2, t, 5), T["interlocks"].append([D, t]))
    bub(380, 300, "LSLL", a + "03"); tap((330, 300), (366, 300)); dia(470, 320, I1); sig((394, 300), (470, 300), (470, 306))
    if "C01" in bad: E("C01", I1); T["ce"].append([I1, f"LSLL-{a}03", "(none found)"])
    else: sig((470, 334), (470, 538)); sig((484, 320), (530, 320), (530, 640), (470, 640), (470, 658)); T["ce"] += [[I1, f"LSLL-{a}03", p] for p in (PA, PB)]
    bub(235, 60, "PSHH", a + "04"); tap((249, 60), (275, 60), (275, 150)); dia(200, 115, I2); sig((235, 74), (235, 115), (214, 115)); sig((200, 129), (200, 195)); T["ce"].append([I2, f"PSHH-{a}04", f"XV-{a}01"])
    # data block, title, registers
    dp = 12; eqs = [(V, "FEED SURGE DRUM", 20 + i % 7 * 5, "m3", dp, 120), (PA, "FEED PUMP", 80 + i % 5 * 10, "m3/h", 25, 120), (PB, "FEED PUMP (SPARE)", 80 + i % 5 * 10, "m3/h", 25, 120), (EX, "FEED COOLER", 1500 + i % 6 * 100, "kW", 25, 150)]
    for k, (t, s, c, u, p, q) in enumerate(eqs):
        C.text(60, 745 + k * 11, f"{t} | {s} | CAP {c} {u} | DP {p} barg | DT {q} C", 6.5, False); cc = c
        if "Q02" in bad and t == PA: cc = c + 15; E("Q02", PA)
        if "Q01" in bad and t == EX: E("Q01", EX); continue
        reg["eq"].append([t, s, cc, u, p, q])
    rng = {"LT": ("0-100 %", ""), "LIC": ("0-100 %", "50 %"), "FT": ("0-150 m3/h", ""), "FIC": ("0-150 m3/h", "90 m3/h"), "PI": ("0-40 barg", ""), "TI": ("0-200 C", ""), "LSLL": ("0-100 %", "10 %"), "PSHH": ("0-16 barg", "10.5 barg")}
    for d_, t in [x for x in T["instruments"] if x[0] == D]:
        r, s = rng[t.split("-")[0]]
        if "I01" in bad and t.startswith("TI"): E("I01", t); continue
        if "C02" in bad and t.startswith("PSHH"): s = ""; E("C02", t)
        reg["ins"].append([t, r, s])
    sp = 13.5 if "V03" in bad else 12
    if "V03" in bad: E("V03", f"PSV-{a}01")
    reg["ins"].append([f"PSV-{a}01", "", f"{sp} barg"])
    if "I02" in bad: reg["ins"].append([f"PT-{a}99", "0-25 barg", ""]); E("I02", f"PT-{a}99", "")
    C.text(900, 760, f"DWG NO: {D}", 9, False); C.text(900, 775, "REV: 2", 9, False); C.text(900, 790, "TEST DRAWING - NOT A REAL PLANT", 7, False)
    tr = {"1": ["B.L." if not i else dw(i - 1), V], 2: [V, PA], 3: [f"LINE {L[2]}", PB], 4: [PA, EX], 5: [PB, f"LINE {L[4]}"], 6: [EX, dw(i + 1) if i < n - 1 else "B.L."], 7: [V, f"PSV-{a}01"], 8: [f"PSV-{a}01", "FLARE"]}
    if dem: tr[9] = [f"LINE {L[6]}", "OPEN END"]
    if tie: tr[10] = [f"LINE {L[6]}", "B.L."]
    T["lines"] += [[D, L[int(k)], *v] for k, v in tr.items()]
    return D

PLAN = ["L01", "V01", "Q02", "I03", "L03", "C01", "T01", "V02", "L04", "V03", "D01", "O01x", "Q01", "L05", "I01", "I02", "L07", "C02"]
def make(out, n, seed=7, fmt="pdf", errors=True):
    rnd = random.Random(seed); dd, rr = os.path.join(out, "drawings"), os.path.join(out, "registers"); os.makedirs(dd, exist_ok=True); os.makedirs(rr, exist_ok=True)
    T = {k: [] for k in ("lines", "valves", "equipment", "instruments", "specialties", "interlocks", "tieins", "ce", "loops", "errors")}; reg = dict(eq=[], ins=[])
    for i in range(n):
        bad = [PLAN[(2 * i + k) % len(PLAN)] for k in (0, 1)] if errors else []
        C = {"dxf": Dxf, "messy": Messy}.get(fmt, Pdf)(1190, 842); D = sheet(C, i, n, rnd, bad, T, reg); C.save(os.path.join(dd, D.replace("&", "")), fmt == "scan")
    for f, h, R in (("equipment_datasheets.csv", ["tag", "service", "capacity", "unit", "design_p", "design_t"], reg["eq"]), ("instrument_register.csv", ["tag", "range", "setpoint"], reg["ins"])):
        with open(os.path.join(rr, f), "w", newline="") as q: w = csv.writer(q); w.writerow(h); w.writerows(R)
    json.dump(T, open(os.path.join(out, "truth.json"), "w"), indent=1); print(f"{n} test sheets written to {out} ({len(T['errors'])} planted errors)")
