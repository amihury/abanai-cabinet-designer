"""Cabinet geometry, cut list and price. Pure logic, no Streamlit.

Axes (mm): x = width (left->right), y = depth (front=0 -> back), z = height (floor=0).
"""
from collections import Counter
from dataclasses import dataclass
import math

import pandas as pd

SHELF, DRAWER, DOOR, ROD = "מדף", "מגירה", "דלת", "מוט תלייה"
ITEM_TYPES = [SHELF, DRAWER, DOOR, ROD]

RAIL_GAP = 13      # side clearance per drawer rail, mm
DRAWER_BACK_GAP = 20  # clearance between drawer box and cabinet back, mm
ROD_SIZE = 25

# ASSUMPTIONS (defaults, to be confirmed by the carpenter):
SHEET_W, SHEET_H = 2440, 1220  # standard sheet, mm
KERF = 4             # saw blade thickness, mm
TRIM = 10            # edge trim per sheet side, mm
BANDING_OVERHANG = 30  # trim allowance added to each banded edge, mm


@dataclass(frozen=True)
class Panel:
    name: str
    x: float
    y: float
    z: float
    w: float  # along x
    d: float  # along y
    h: float  # along z
    kind: str  # carcass/shelf/drawer_front/drawer_box/door/back/rod
    material: str  # board/back/none


def even_shelves(height, t, n):
    """Bottom-face heights of n shelves evenly spaced inside the carcass."""
    gap = (height - 2 * t - n * t) / (n + 1)
    return [t + i * gap + (i - 1) * t for i in range(1, n + 1)]


def default_col_widths(width, t, n):
    return [(width - 2 * t - (n - 1) * t) / n] * n


def _carcass(W, H, D, t, back_t, col_widths):
    panels = [
        Panel("דופן", 0, 0, 0, t, D, H, "carcass", "board"),
        Panel("דופן", W - t, 0, 0, t, D, H, "carcass", "board"),
        Panel("תחתית", t, 0, 0, W - 2 * t, D, t, "carcass", "board"),
        Panel("תקרה", t, 0, H - t, W - 2 * t, D, t, "carcass", "board"),
        Panel("גב", 0, D, 0, W, back_t, H, "back", "back"),
    ]
    x = t
    for w in col_widths[:-1]:
        x += w
        panels.append(Panel("מחיצה", x, 0, t, t, D, H - 2 * t, "carcass", "board"))
        x += t
    return panels


def _col_x(t, col_widths):
    xs, x = [], t
    for w in col_widths:
        xs.append(x)
        x += w + t
    return xs


def _drawer(cx, cw, z, h, D, t, back_t):
    box_w, box_d, box_h = cw - 2 * RAIL_GAP, D - DRAWER_BACK_GAP, h - 40
    bx = cx + RAIL_GAP
    return [
        Panel("חזית מגירה", cx, -t, z, cw, t, h, "drawer_front", "board"),
        Panel("צד מגירה", bx, 0, z + 10, t, box_d, box_h, "drawer_box", "board"),
        Panel("צד מגירה", bx + box_w - t, 0, z + 10, t, box_d, box_h, "drawer_box", "board"),
        Panel("גב מגירה", bx + t, box_d - t, z + 10, box_w - 2 * t, t, box_h, "drawer_box", "board"),
        Panel("תחתית מגירה", bx, 0, z + 10, box_w, box_d, back_t, "drawer_box", "back"),
    ]


def _validate(item, n_cols, H, t):
    col, typ, z, h = item["col"], item["type"], item["z"], item["height"]
    if typ not in ITEM_TYPES:
        raise ValueError(f"סוג רכיב לא מוכר: {typ}")
    if not (1 <= col <= n_cols):
        raise ValueError(f"{typ}: עמודה {col} לא קיימת (יש {n_cols})")
    if typ in (DRAWER, DOOR) and not (h and h > 0):
        raise ValueError(f"{typ} בעמודה {col}: חסר גובה")
    top = z + (t if typ == SHELF else ROD_SIZE if typ == ROD else h)
    if not (z >= t and top <= H - t):
        raise ValueError(f"{typ} בעמודה {col}: גובה {z} חורג מגבולות הארון")


def build_panels(width, height, depth, t, back_t, col_widths, items):
    """items: iterable of dicts {col (1-based), type, z (mm from floor), height (mm)}."""
    if any(not (w > 0) for w in col_widths):
        raise ValueError("רוחב עמודה חייב להיות חיובי")
    inner = width - 2 * t - (len(col_widths) - 1) * t
    if abs(sum(col_widths) - inner) > 1:
        raise ValueError(f"סכום רוחבי העמודות ({sum(col_widths):.0f}) חייב להיות {inner:.0f} מ\"מ")

    D = depth - back_t  # usable depth in front of the back panel
    panels = _carcass(width, height, D, t, back_t, col_widths)
    xs = _col_x(t, col_widths)
    for item in items:
        _validate(item, len(col_widths), height, t)
        cx, cw = xs[item["col"] - 1], col_widths[item["col"] - 1]
        typ, z, h = item["type"], item["z"], item["height"]
        if typ == SHELF:
            panels.append(Panel("מדף", cx, 0, z, cw, D, t, "shelf", "board"))
        elif typ == DRAWER:
            panels.extend(_drawer(cx, cw, z, h, D, t, back_t))
        elif typ == DOOR:
            panels.append(Panel("דלת", cx, -t, z, cw, t, h, "door", "board"))
        else:
            panels.append(Panel("מוט תלייה", cx, D / 2, z, cw, ROD_SIZE, ROD_SIZE, "rod", "none"))
    return panels


def baseline_panels(width, height, depth, t, back_t, col_widths, items):
    """Panels of previously-approved items rebuilt in the current geometry; items that no longer fit are skipped."""
    fit = []
    for item in items:
        try:
            _validate(item, len(col_widths), height, t)
            fit.append(item)
        except ValueError:
            pass
    return build_panels(width, height, depth, t, back_t, col_widths, fit)


def _dims(p):
    return sorted((round(p.w, 1), round(p.d, 1), round(p.h, 1)), reverse=True)


# Edge banding rules (ASSUMPTIONS, easy to edit): (kind, name) -> function(panel) -> edge lengths.
# Carcass sides/dividers: front edge (h); bottom/top/shelves: front edge (w);
# doors and drawer fronts: all 4 edges; drawer sides/back: top edge; back panels and rods: none.
_BANDING_RULES = {
    ("carcass", "דופן"): lambda p: [p.h],
    ("carcass", "תחתית"): lambda p: [p.w],
    ("carcass", "תקרה"): lambda p: [p.w],
    ("carcass", "מחיצה"): lambda p: [p.h],
    ("shelf", "מדף"): lambda p: [p.w],
    ("door", "דלת"): lambda p: [p.w, p.w, p.h, p.h],
    ("drawer_front", "חזית מגירה"): lambda p: [p.w, p.w, p.h, p.h],
    ("drawer_box", "צד מגירה"): lambda p: [p.d],
    ("drawer_box", "גב מגירה"): lambda p: [p.w],
}


def banding_edges(p):
    """Lengths (mm) of each banded edge of a panel."""
    if p.material != "board":
        return []
    rule = _BANDING_RULES.get((p.kind, p.name))
    return [float(e) for e in rule(p)] if rule else []


def banding_counts(p):
    """(n_long, n_short): banded edges along the cut length / along the cut width."""
    length, width = _dims(p)[:2]
    n_long = n_short = 0
    for e in banding_edges(p):
        if abs(e - length) <= 0.5 and n_long < 2:
            n_long += 1
        elif abs(e - width) <= 0.5 and n_short < 2:
            n_short += 1
        elif abs(e - length) <= 0.5:
            n_short += 1
    return n_long, n_short


def changed_panels(panels, approved, baseline):
    """Panels that are new cut pieces vs `approved`, or that moved relative to `baseline`."""
    sig = lambda p: (p.name, p.material, *_dims(p))
    left, approved_set = Counter(sig(p) for p in approved), set(approved)
    cut_changed = set()
    for p in sorted(panels, key=lambda p: p not in approved_set):
        if left[sig(p)] <= 0:
            cut_changed.add(p)
        else:
            left[sig(p)] -= 1
    return cut_changed | (set(panels) - set(baseline))


def cut_list(panels):
    rows = [(p.name, *_dims(p)[:2], _dims(p)[2], *banding_counts(p)) for p in panels if p.material != "none"]
    keys = ["שם", "אורך", "רוחב", "עובי", "קנט אורך", "קנט רוחב"]
    df = pd.DataFrame(rows, columns=keys)
    return df.groupby(keys, as_index=False).size().rename(columns={"size": "כמות"})


def banding_total_m(panels, overhang=BANDING_OVERHANG):
    """Total banding in meters, each edge plus a trim allowance."""
    return sum(e + overhang for p in panels for e in banding_edges(p)) / 1000


@dataclass(frozen=True)
class Placement:
    label: str
    x: float
    y: float
    w: float
    h: float
    rotated: bool


def nest(parts, sheet_w=SHEET_W, sheet_h=SHEET_H, kerf=KERF, trim=TRIM, allow_rotate=True):
    """Guillotine bin packing (first-fit-decreasing, best-area-fit).

    parts: list of (label, length, width). Returns a list of sheets, each a list of Placement.
    Without rotation the part length runs along sheet_w.
    """
    uw, uh = sheet_w - 2 * trim, sheet_h - 2 * trim
    order = sorted(parts, key=lambda q: (-q[1] * q[2], -max(q[1], q[2])))
    sheets, frees = [], []  # frees[i]: list of free rects (x, y, w, h) of sheet i
    for label, length, width in order:
        orients = [(length, width, False)]
        if allow_rotate and length != width:
            orients.append((width, length, True))
        if not any(pw <= uw and ph <= uh for pw, ph, _ in orients):
            raise ValueError(f"החלק {label} ({length:.0f}×{width:.0f}) גדול מהלוח ({sheet_w}×{sheet_h})")
        best = None  # (waste, sheet, rect index, rotated, w, h); open sheets first, new sheet if none fits
        for si, rects in enumerate(frees + [[(trim, trim, uw, uh)]]):
            if best and si == len(sheets):
                break
            for ri, (_, _, fw, fh) in enumerate(rects):
                for pw, ph, rot in orients:
                    if pw <= fw and ph <= fh:
                        cand = (fw * fh - pw * ph, si, ri, rot, pw, ph)
                        if best is None or cand < best:
                            best = cand
        waste, si, ri, rot, pw, ph = best
        if si == len(sheets):
            sheets.append([])
            frees.append([(trim, trim, uw, uh)])
        fx, fy, fw, fh = frees[si].pop(ri)
        sheets[si].append(Placement(label, fx, fy, pw, ph, rot))
        rw, rh = fw - pw, fh - ph
        if rw < rh:  # shorter-axis split: horizontal cut, right piece only as tall as the part
            right, top = (fx + pw + kerf, fy, rw - kerf, ph), (fx, fy + ph + kerf, fw, rh - kerf)
        else:
            right, top = (fx + pw + kerf, fy, rw - kerf, fh), (fx, fy + ph + kerf, pw, rh - kerf)
        frees[si] += [r for r in (right, top) if r[2] > 0 and r[3] > 0]
    return sheets


def nest_panels(panels, material, **kw):
    parts = [(p.name, *_dims(p)[:2]) for p in panels if p.material == material]
    return nest(parts, **kw)


def sheet_usage(sheets, sheet_w=SHEET_W, sheet_h=SHEET_H):
    """Fraction (0..1) of total sheet area covered by parts."""
    if not sheets:
        return 0.0
    return sum(pl.w * pl.h for s in sheets for pl in s) / (len(sheets) * sheet_w * sheet_h)


def price(panels, price_m2_board, price_m2_back, drawer_rail, hinge_per_door,
          banding_per_m=0.0, sheets=None, sheet_price_board=0.0, sheet_price_back=0.0):
    def area(material):
        return sum(math.prod(_dims(p)[:2]) for p in panels if p.material == material) / 1e6

    board_m2, back_m2 = area("board"), area("back")
    if sheets is None:
        material = board_m2 * price_m2_board + back_m2 * price_m2_back
    else:
        material = sheets["board"] * sheet_price_board + sheets["back"] * sheet_price_back
    banding_m = banding_total_m(panels)
    banding = banding_m * banding_per_m
    hardware = (sum(p.kind == "drawer_front" for p in panels) * drawer_rail
                + sum(p.kind == "door" for p in panels) * hinge_per_door)
    return {"board_m2": board_m2, "back_m2": back_m2, "material": material, "banding_m": banding_m,
            "banding": banding, "hardware": hardware, "sheets": sheets,
            "total": material + banding + hardware}
