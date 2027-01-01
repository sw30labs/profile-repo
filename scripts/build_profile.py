#!/usr/bin/env python3
"""build_profile.py - turn a profile.json spec into one self-contained HTML repository profile.

Standard library only. Usage:

    python build_profile.py profile.json out.html

The page holds: a classification banner, a title block, a document control page, an optional
summary, figures (grid diagrams and layer stacks), an optional aside, appendices and a footer.

Grid diagrams are laid out on a fixed column grid; every connector is routed automatically as a
straight line, an L (one rounded elbow) or a Z (two rounded elbows), never a diagonal. Labels are
placed on open canvas. If a connector or a label cannot be placed cleanly the build stops and says
which one, so the spec can be rearranged.

Exit 0 = built and every internal check passed; 1 = spec or layout problems (listed); 2 = bad input.
Design system adapted from the MIT-licensed `diagram-design` skill by Cathryn Lavery.
"""

import argparse
import json
import math
import re
import sys
from html import escape

# ---------------------------------------------------------------- design tokens
PAPER, INK, MUTED, SOFT = "#f6f1ea", "#231a20", "#6e5b63", "#8a7680"
ACCENT, LINK, RULE = "#8c1d40", "#2f4b7c", "rgba(35,26,32,0.12)"
ACCENT_INK = "#6b1530"
CHIP_STROKE = "rgba(35,26,32,0.28)"
COLORS = {"muted": MUTED, "link": LINK, "soft": SOFT, "accent": ACCENT}

TREAT = {
    "external": f'fill="#231a20" fill-opacity="0.03" stroke="#231a20" stroke-opacity="0.30"',
    "person": f'fill="#6e5b63" fill-opacity="0.10" stroke="#8a7680"',
    "step": f'fill="#fffdfb" stroke="#231a20"',
    "focal": f'fill="#8c1d40" fill-opacity="0.10" stroke="#8c1d40"',
    "store": f'fill="#231a20" fill-opacity="0.05" stroke="#6e5b63"',
    "optional": f'fill="#231a20" fill-opacity="0.02" stroke="#231a20" stroke-opacity="0.20" stroke-dasharray="4 3"',
}

KIND_DEFAULT_LABEL = {
    "external": "Outside system", "person": "Person", "step": "Step", "focal": "Main output",
    "store": "Data store", "optional": "Optional or not live",
}
EDGE_DEFAULT_LABEL = {
    "link": "crosses the system edge", "link-dashed": "Not live yet", "muted": "Internal",
    "muted-dashed": "Optional flow", "soft": "Related flow", "soft-dashed": "Outside the system",
    "accent": "Key flow", "accent-dashed": "Key flow, not live",
}

# width estimates in px per character (kept generous so real fonts fit)
NAME_CW, SUB_CW, EYE_CW, KEY_CW, LAB_CW, ITEM_CW = 7.2, 4.7, 5.4, 5.3, 5.44, 7.2
W = 1040
LEFT = 40
PRESETS = {2: (320, 320), 3: (208, 168), 4: (168, 96)}
MAX_NODES, MAX_EDGES, MAX_ACCENT = 9, 12, 2
CARDS = ("one", "zero_one", "many", "one_many", "zero_many")
TOP_PAD = 24

problems = []


class SpecError(Exception):
    pass


def fail(msg):
    problems.append(msg)


def esc(text):
    return escape(str(text), quote=True)


def snap4(v):
    return int(round(v / 4.0)) * 4


# ------------------------------------------------------------------ geometry helpers
class Rect:
    __slots__ = ("x", "y", "w", "h")

    def __init__(self, x, y, w, h):
        self.x, self.y, self.w, self.h = x, y, w, h

    @property
    def r(self):
        return self.x + self.w

    @property
    def b(self):
        return self.y + self.h

    @property
    def cx(self):
        return self.x + self.w / 2

    @property
    def cy(self):
        return self.y + self.h / 2

    def inflate(self, m):
        return Rect(self.x - m, self.y - m, self.w + 2 * m, self.h + 2 * m)

    def overlaps(self, o):
        return not (self.r <= o.x or o.r <= self.x or self.b <= o.y or o.b <= self.y)

    def tup(self):
        return (self.x, self.y, self.w, self.h)


def seg_hits_rect(p, q, rect):
    (x1, y1), (x2, y2) = p, q
    if y1 == y2:
        if not (rect.y < y1 < rect.b):
            return False
        lo, hi = sorted((x1, x2))
        return lo < rect.r and hi > rect.x
    if not (rect.x < x1 < rect.r):
        return False
    lo, hi = sorted((y1, y2))
    return lo < rect.b and hi > rect.y


def seg_rect(p, q, pad=0.6):
    (x1, y1), (x2, y2) = p, q
    return Rect(min(x1, x2) - pad, min(y1, y2) - pad, abs(x2 - x1) + 2 * pad, abs(y2 - y1) + 2 * pad)


def lattice(lo, hi, prefer, step=8):
    if hi < lo:
        return []
    start = int(math.ceil(lo / step) * step)
    vals = list(range(start, int(math.floor(hi)) + 1, step))
    vals.sort(key=lambda v: (abs(v - prefer), v))
    return vals


def text_fits(text, cw, room, where):
    need_px = len(text) * cw
    if need_px > room:
        fail(f"{where}: text '{text}' needs about {need_px:.0f}px but only {room:.0f}px fit - shorten it")


# ---------------------------------------------------------------- spec helpers
def need(obj, key, where, kind=None):
    if not isinstance(obj, dict) or key not in obj:
        raise SpecError(f"{where}: missing '{key}'")
    val = obj[key]
    if kind is not None and not isinstance(val, kind):
        raise SpecError(f"{where}: '{key}' has the wrong type (expected {kind.__name__})")
    return val


def as_lines(val):
    if val is None:
        return []
    if isinstance(val, str):
        return [val]
    return [str(v) for v in val]


# ---------------------------------------------------------------- markers
def arrow_markers(slug):
    out = []
    for name, col in COLORS.items():
        out.append(f'<marker id="{slug}-arrow-{name}" viewBox="0 0 10 10" refX="10" refY="5" markerWidth="8" '
                   f'markerHeight="8" markerUnits="userSpaceOnUse" orient="auto"><path d="M0,1 L10,5 L0,9 z" '
                   f'fill="{col}"/></marker>')
        out.append(f'<marker id="{slug}-arrowstart-{name}" viewBox="0 0 10 10" refX="0" refY="5" markerWidth="8" '
                   f'markerHeight="8" markerUnits="userSpaceOnUse" orient="auto"><path d="M10,1 L0,5 L10,9 z" '
                   f'fill="{col}"/></marker>')
    return out


def erd_markers(slug):
    s = f'fill="none" stroke="{MUTED}" stroke-width="1.25"'
    c = f'fill="{PAPER}" stroke="{MUTED}" stroke-width="1.25"'
    head = 'viewBox="0 0 16 12" markerWidth="20" markerHeight="15" markerUnits="userSpaceOnUse" orient="auto"'
    end = {
        "one": f'<path d="M10,0 V12" {s}/>',
        "zero_one": f'<path d="M12,0 V12" {s}/><circle cx="5" cy="6" r="3.5" {c}/>',
        "many": f'<path d="M4,6 L16,0 M4,6 L16,12" {s}/>',
        "one_many": f'<path d="M10,0 V12" {s}/><path d="M2,6 L10,0 M2,6 L10,12" {s}/>',
        "zero_many": f'<circle cx="4" cy="6" r="3.5" {c}/><path d="M12,6 L4,0 M12,6 L4,12" {s}/>',
    }
    start = {
        "one": f'<path d="M6,0 V12" {s}/>',
        "zero_one": f'<path d="M4,0 V12" {s}/><circle cx="11" cy="6" r="3.5" {c}/>',
        "many": f'<path d="M12,6 L0,0 M12,6 L0,12" {s}/>',
        "one_many": f'<path d="M6,0 V12" {s}/><path d="M14,6 L6,0 M14,6 L6,12" {s}/>',
        "zero_many": f'<circle cx="12" cy="6" r="3.5" {c}/><path d="M4,6 L12,0 M4,6 L12,12" {s}/>',
    }
    out = []
    for name, table in (("end", end), ("start", start)):
        for card, body in table.items():
            out.append(f'<marker id="{slug}-erd-{name}-{card}" {head}>{body}</marker>')
    return out


# ---------------------------------------------------------------- routing helpers
def simplify(pts):
    out = []
    for p in pts:
        if not out or p != out[-1]:
            out.append(p)
    changed = True
    while changed and len(out) > 2:
        changed = False
        res = [out[0]]
        for i in range(1, len(out) - 1):
            a, b, c = res[-1], out[i], out[i + 1]
            if (a[0] == b[0] == c[0]) or (a[1] == b[1] == c[1]):
                dot = (b[0] - a[0]) * (c[0] - b[0]) + (b[1] - a[1]) * (c[1] - b[1])
                if dot > 0:
                    changed = True
                    continue
            res.append(b)
        res.append(out[-1])
        out = res
    return out


def rounded_path(pts, r=8.0):
    """Orthogonal polyline -> SVG path with rounded elbows."""
    pts = simplify(pts)
    if len(pts) == 2:
        return f"M{pts[0][0]:g},{pts[0][1]:g} L{pts[1][0]:g},{pts[1][1]:g}"
    d = [f"M{pts[0][0]:g},{pts[0][1]:g}"]
    for i in range(1, len(pts) - 1):
        p0, p1, p2 = pts[i - 1], pts[i], pts[i + 1]
        v1 = (p1[0] - p0[0], p1[1] - p0[1])
        v2 = (p2[0] - p1[0], p2[1] - p1[1])
        l1, l2 = math.hypot(*v1), math.hypot(*v2)
        rr = min(r, l1 / 2, l2 / 2)
        a = (p1[0] - v1[0] / l1 * rr, p1[1] - v1[1] / l1 * rr)
        b = (p1[0] + v2[0] / l2 * rr, p1[1] + v2[1] / l2 * rr)
        d.append(f"L{a[0]:g},{a[1]:g} Q{p1[0]:g},{p1[1]:g} {b[0]:g},{b[1]:g}")
    d.append(f"L{pts[-1][0]:g},{pts[-1][1]:g}")
    return " ".join(d)


def path_segments(pts):
    pts = simplify(pts)
    return list(zip(pts[:-1], pts[1:]))


def seg_intersects(p, q, tp, tq, eps=0.01):
    """True when two orthogonal segments properly cross or overlap."""
    h1 = abs(p[1] - q[1]) < eps
    h2 = abs(tp[1] - tq[1]) < eps
    if h1 and h2:
        if abs(p[1] - tp[1]) >= 1:
            return False
        a1, a2 = sorted((p[0], q[0]))
        b1, b2 = sorted((tp[0], tq[0]))
        return a1 < b2 - eps and b1 < a2 - eps
    if not h1 and not h2:
        if abs(p[0] - tp[0]) >= 1:
            return False
        a1, a2 = sorted((p[1], q[1]))
        b1, b2 = sorted((tp[1], tq[1]))
        return a1 < b2 - eps and b1 < a2 - eps
    if h1:
        h, v = (p, q), (tp, tq)
    else:
        h, v = (tp, tq), (p, q)
    hx1, hx2 = sorted((h[0][0], h[1][0]))
    hy = h[0][1]
    vy1, vy2 = sorted((v[0][1], v[1][1]))
    vx = v[0][0]
    return hx1 - eps <= vx <= hx2 + eps and vy1 - eps <= hy <= vy2 + eps


def parallel_close(p, q, tp, tq, gap=12):
    h1 = abs(p[1] - q[1]) < 0.01
    h2 = abs(tp[1] - tq[1]) < 0.01
    if h1 != h2:
        return False
    if h1:
        if abs(p[1] - tp[1]) >= gap:
            return False
        a1, a2 = sorted((p[0], q[0]))
        b1, b2 = sorted((tp[0], tq[0]))
        return a1 < b2 + gap and b1 < a2 + gap
    if abs(p[0] - tp[0]) >= gap:
        return False
    a1, a2 = sorted((p[1], q[1]))
    b1, b2 = sorted((tp[1], tq[1]))
    return a1 < b2 + gap and b1 < a2 + gap


def side_slots(box, side, used, limit=3):
    """Free attach points on one side, nearest the centre first, 16px apart."""
    if side in ("left", "right"):
        fixed = box.x if side == "left" else box.r
        base = snap4(box.cy)
        lo, hi = box.y + 12, box.b - 12
    else:
        fixed = box.y if side == "top" else box.b
        base = snap4(box.cx)
        lo, hi = box.x + 12, box.r - 12
    cands = [base]
    for d in range(16, 600, 16):
        cands.append(snap4(base + d))
        cands.append(snap4(base - d))
    out = []
    for c in cands:
        if c < lo or c > hi:
            continue
        if any(abs(c - u) < 16 for u in used):
            continue
        if any(abs(c - u) < 16 for u in out):
            continue
        out.append(c)
        if len(out) >= limit:
            break
    return [(fixed, c) if side in ("left", "right") else (c, fixed) for c in out]


def normal_of(side):
    return {"left": (-1, 0), "right": (1, 0), "top": (0, -1), "bottom": (0, 1)}[side]


def route_candidates(pa, na, pb, nb):
    """Candidate orthogonal routes from a to b that leave a and enter b along their normals."""
    stub = 16
    a1 = (pa[0] + na[0] * stub, pa[1] + na[1] * stub)
    b1 = (pb[0] + nb[0] * stub, pb[1] + nb[1] * stub)
    ax, ay = na[0] != 0, na[1] != 0
    bx, by = nb[0] != 0, nb[1] != 0
    cands = []
    if ax and bx:
        if na[0] == -nb[0] and abs(pa[1] - pb[1]) < 1:
            cands.append(("straight", [pa, pb]))
        for x in lattice(min(a1[0], b1[0]), max(a1[0], b1[0]), (a1[0] + b1[0]) / 2):
            cands.append(("Z", [pa, a1, (x, a1[1]), (x, b1[1]), b1, pb]))
        if not cands:
            cands.append(("Z", [pa, a1, (b1[0], a1[1]), b1, pb]))
        for y in lattice(min(a1[1], b1[1]) - 48, min(a1[1], b1[1]) - 8, a1[1]):
            cands.append(("Z2", [pa, a1, (a1[0], y), (b1[0], y), b1, pb]))
        for y in lattice(max(a1[1], b1[1]) + 8, max(a1[1], b1[1]) + 48, a1[1]):
            cands.append(("Z2", [pa, a1, (a1[0], y), (b1[0], y), b1, pb]))
    elif ay and by:
        if na[1] == -nb[1] and abs(pa[0] - pb[0]) < 1:
            cands.append(("straight", [pa, pb]))
        for y in lattice(min(a1[1], b1[1]), max(a1[1], b1[1]), (a1[1] + b1[1]) / 2):
            cands.append(("Z", [pa, a1, (a1[0], y), (b1[0], y), b1, pb]))
        if not cands:
            cands.append(("Z", [pa, a1, (a1[0], b1[1]), b1, pb]))
        for x in lattice(min(a1[0], b1[0]) - 48, min(a1[0], b1[0]) - 8, a1[0]):
            cands.append(("Z2", [pa, a1, (x, a1[1]), (x, b1[1]), b1, pb]))
        for x in lattice(max(a1[0], b1[0]) + 8, max(a1[0], b1[0]) + 48, a1[0]):
            cands.append(("Z2", [pa, a1, (x, a1[1]), (x, b1[1]), b1, pb]))
    elif ax and by:
        cands.append(("L", [pa, a1, (b1[0], a1[1]), b1, pb]))
        cands.append(("Z", [pa, a1, (a1[0], b1[1]), b1, pb]))
    else:
        cands.append(("L", [pa, a1, (a1[0], b1[1]), b1, pb]))
        cands.append(("Z", [pa, a1, (b1[0], a1[1]), b1, pb]))
    return cands


def route_all(edges, boxes, obstacle_map):
    """Route every edge; obstacle_map holds inflated rects keyed by node id or 'ann-N'."""
    routed = []
    taken = []
    attach = {}
    sides = ("right", "left", "bottom", "top")
    for idx, e in enumerate(edges):
        a, b = boxes[e["from"]], boxes[e["to"]]
        best = None
        for sa in sides:
            for sb in sides:
                na, nb = normal_of(sa), normal_of(sb)
                for pa in side_slots(a, sa, attach.get((e["from"], sa), [])):
                    for pb in side_slots(b, sb, attach.get((e["to"], sb), [])):
                        for kind, pts in route_candidates(pa, na, pb, nb):
                            pts = simplify(pts)
                            segs = path_segments(pts)
                            cost = _route_cost(segs, kind, pts, e, obstacle_map, taken, boxes)
                            if cost is not None and (best is None or cost < best[0]):
                                best = (cost, pts, kind, sa, sb)
        if best is None:
            fail(f"edge {idx} ({e['from']} -> {e['to']}): cannot be routed - move the two boxes into the same row or column or free the cells between them")
            continue
        _, pts, kind, sa, sb = best
        for p, q in path_segments(pts):
            taken.append((p, q))
        attach.setdefault((e["from"], sa), []).append(pts[0][1] if sa in ("left", "right") else pts[0][0])
        attach.setdefault((e["to"], sb), []).append(pts[-1][1] if sb in ("left", "right") else pts[-1][0])
        routed.append((e, pts, kind))
    return routed


def _route_cost(segs, kind, pts, e, obstacle_map, taken, boxes):
    cost = {"straight": 0, "L": 8, "Z": 14, "Z2": 24}[kind]
    length = sum(abs(p[0] - q[0]) + abs(p[1] - q[1]) for p, q in segs)
    cost += length * 0.01
    for i in range(len(segs) - 1):
        a, b = segs[i]
        c, d = segs[i + 1]
        if (b[0] - a[0]) * (d[0] - c[0]) + (b[1] - a[1]) * (d[1] - c[1]) < 0:
            return None
    for p, q in segs:
        for key, rect in obstacle_map.items():
            if key == e["from"] or key == e["to"]:
                continue
            if seg_hits_rect(p, q, rect):
                return None
        for key in (e["from"], e["to"]):
            box = boxes[key]
            if seg_hits_rect(p, q, box) or _runs_along(p, q, box):
                return None
        for tp, tq in taken:
            if seg_intersects(p, q, tp, tq):
                return None
            if parallel_close(p, q, tp, tq, 12):
                return None
    for p in (pts[0], pts[-1]):
        for key, box in boxes.items():
            if key == e["from"] or key == e["to"]:
                continue
            if box.x < p[0] < box.r and box.y < p[1] < box.b:
                return None
    return cost


def _runs_along(p, q, box, eps=0.5):
    """True when a segment lies on one of the box's border lines (slides along the edge)."""
    if abs(p[1] - q[1]) < eps:
        y = p[1]
        if abs(y - box.y) < eps or abs(y - box.b) < eps:
            lo, hi = sorted((p[0], q[0]))
            return lo < box.r - eps and hi > box.x + eps
    if abs(p[0] - q[0]) < eps:
        x = p[0]
        if abs(x - box.x) < eps or abs(x - box.r) < eps:
            lo, hi = sorted((p[1], q[1]))
            return lo < box.b - eps and hi > box.y + eps
    return False


def edge_label_w(text, columns):
    if not text:
        return 0
    return len(text) * LAB_CW + 10


def _positions(lo, hi, half, prefer):
    """Candidate centre positions along a segment, nearest the preferred point first."""
    a, b = lo + half + 4, hi - half - 4
    if b < a:
        return []
    mid = min(max(prefer, a), b)
    vals = [mid]
    d = 8
    while len(vals) < 24 and d < (hi - lo):
        vals.append(mid + d)
        vals.append(mid - d)
        d += 8
    return [v for v in vals if a <= v <= b]


def place_label(pts, lw, lh, obstacles, labels, all_segs):
    """Place the label mask near the middle of the longest segment, on open canvas."""
    segs = path_segments(pts)
    segs.sort(key=lambda s: -(abs(s[0][0] - s[1][0]) + abs(s[0][1] - s[1][1])))
    for p, q in segs:
        horizontal = abs(p[1] - q[1]) < 0.01
        length = abs(q[0] - p[0]) + abs(q[1] - p[1])
        if horizontal:
            if lw + 8 > length:
                continue
            lo, hi = sorted((p[0], q[0]))
            for cx in _positions(lo, hi, lw / 2, (p[0] + q[0]) / 2):
                for y in (p[1] - lh - 4, p[1] + 4):
                    r = Rect(snap4(cx - lw / 2), snap4(y), lw, lh)
                    if _label_ok(r, obstacles, labels, all_segs):
                        return r
        else:
            if lh + 8 > length:
                continue
            lo, hi = sorted((p[1], q[1]))
            for cy in _positions(lo, hi, lh / 2, (p[1] + q[1]) / 2):
                for x in (p[0] + 4, p[0] - lw - 4):
                    r = Rect(snap4(x), snap4(cy - lh / 2), lw, lh)
                    if _label_ok(r, obstacles, labels, all_segs):
                        return r
    return None


def _label_ok(r, obstacles, labels, all_segs):
    if r.x < 4 or r.r > W - 4:
        return False
    for o in obstacles:
        if r.overlaps(o.inflate(2)):
            return False
    for l in labels:
        if r.overlaps(l.inflate(4)):
            return False
    for p, q in all_segs:
        if seg_hits_rect(p, q, r.inflate(2)):
            return False
    return True


def edge_key(e):
    style = e.get("style", "solid")
    color = e.get("color", "muted")
    if color == "accent":
        return "accent-dashed" if style == "dashed" else "accent"
    if color == "soft":
        return "soft-dashed" if style == "dashed" else "soft"
    if color == "link":
        return "link-dashed" if style == "dashed" else "link"
    return "muted-dashed" if style == "dashed" else "muted"


def parse_edge(e, where):
    if not isinstance(e, (list, tuple)) or len(e) < 2:
        raise SpecError(f"{where}: an edge is [from, to, label, color, style, arrow, card_from, card_to]")
    d = {
        "from": e[0], "to": e[1],
        "label": e[2] if len(e) > 2 and e[2] else "",
        "color": e[3] if len(e) > 3 and e[3] else "muted",
        "style": e[4] if len(e) > 4 and e[4] else "solid",
        "arrow": e[5] if len(e) > 5 and e[5] else "end",
        "card_from": e[6] if len(e) > 6 and e[6] else None,
        "card_to": e[7] if len(e) > 7 and e[7] else None,
    }
    if d["color"] not in COLORS:
        fail(f"{where}: colour '{d['color']}' is not one of muted, link, soft, accent")
    if d["style"] not in ("solid", "dashed"):
        fail(f"{where}: style '{d['style']}' is not solid or dashed")
    if d["arrow"] not in ("end", "start", "both", "none"):
        fail(f"{where}: arrow '{d['arrow']}' is not end, start, both or none")
    for c in (d["card_from"], d["card_to"]):
        if c and c not in CARDS:
            fail(f"{where}: cardinality '{c}' is not one of {', '.join(CARDS)}")
    return d


# ---------------------------------------------------------------- grid figure
def build_grid(fig, slug, fig_id):
    where = f"figure '{fig_id}'"
    columns = fig.get("columns")
    if columns not in PRESETS:
        raise SpecError(f"{where}: columns must be 2, 3 or 4")
    col_w, gutter = PRESETS[columns]
    col_w = fig.get("col_w", col_w)
    gutter = fig.get("gutter", gutter)
    node_h = fig.get("node_h", 80)
    row_gap = fig.get("row_gap", 64)
    for name, v in (("col_w", col_w), ("gutter", gutter), ("node_h", node_h), ("row_gap", row_gap)):
        if v % 4:
            fail(f"{where}: {name} {v} is not a multiple of 4")
    notation = fig.get("notation")
    top_pad = 36 if fig.get("boundaries") else TOP_PAD
    raw_nodes = need(fig, "nodes", where)
    raw_edges = need(fig, "edges", where)
    if len(raw_nodes) > MAX_NODES:
        fail(f"{where}: {len(raw_nodes)} nodes, budget is {MAX_NODES} - split into an overview and a detail figure")
    if len(raw_edges) > MAX_EDGES:
        fail(f"{where}: {len(raw_edges)} connectors, budget is {MAX_EDGES} - split into an overview and a detail figure")
    if not raw_nodes:
        raise SpecError(f"{where}: no nodes")

    W_INNER = col_w * columns + gutter * (columns - 1)
    X0 = (W - W_INNER) / 2

    nodes = []
    for i, n in enumerate(raw_nodes):
        nid = n.get("id")
        if not nid:
            raise SpecError(f"{where}: node {i} has no id")
        if nid in [x["id"] for x in nodes]:
            fail(f"{where}: duplicate node id '{nid}'")
        r, c = n.get("row", 0), n.get("col", 0)
        rs, cs = n.get("rowspan", 1), n.get("colspan", 1)
        if c < 0 or c + cs > columns or r < 0:
            fail(f"{where}: node '{nid}' is outside the {columns}-column grid")
        kind = n.get("kind", "step")
        if kind not in TREAT:
            fail(f"{where}: node '{nid}' kind '{kind}' is not one of {', '.join(TREAT)}")
        w = snap4(col_w * cs + gutter * (cs - 1))
        h = snap4(node_h * rs + row_gap * (rs - 1))
        x = snap4(X0 + c * (col_w + gutter))
        y = top_pad + r * (node_h + row_gap)
        nodes.append({"id": nid, "row": r, "col": c, "rowspan": rs, "colspan": cs, "kind": kind,
                      "raw": n, "rect": Rect(x, y, w, h)})

    for i, a in enumerate(nodes):
        for b in nodes[i + 1:]:
            if a["rect"].overlaps(b["rect"]):
                fail(f"{where}: nodes '{a['id']}' and '{b['id']}' overlap")

    accent = sum(1 for n in nodes if n["kind"] == "focal")
    for e in raw_edges:
        if len(e) > 3 and e[3] == "accent":
            accent += 1
    if accent > MAX_ACCENT:
        fail(f"{where}: {accent} accent elements, budget is {MAX_ACCENT} (focal nodes plus accent connectors)")

    for n in nodes:
        n["lines"] = _node_lines(n, where, n["rect"].w, n["rect"].h)

    annotations = []
    for ai, a in enumerate(fig.get("annotations", []) or []):
        if not isinstance(a, (list, tuple)) or len(a) < 5:
            raise SpecError(f"{where}: an annotation is [row, col, colspan, boundary, title, lines]")
        row, col, cspan, boundary, title = a[0], a[1], a[2], a[3], a[4]
        lines = as_lines(a[5] if len(a) > 5 else [])
        w = snap4(col_w * cspan + gutter * (cspan - 1))
        h = snap4(max(node_h - 16, 30 + 12 * len(lines)))
        rect = Rect(snap4(X0 + col * (col_w + gutter)), top_pad + row * (node_h + row_gap), w, h)
        for n in nodes:
            if rect.overlaps(n["rect"]):
                fail(f"{where}: annotation '{title}' overlaps node '{n['id']}'")
        limit = int((w - 16) / SUB_CW)
        for line in lines:
            if len(line) > limit:
                fail(f"{where}: annotation line '{line}' is {len(line)} characters; at most {limit}")
        annotations.append({"rect": rect, "boundary": boundary, "title": title or "", "lines": lines})

    boxes = [n["rect"] for n in nodes] + [a["rect"] for a in annotations]

    edges = [parse_edge(e, f"{where} edge {i}") for i, e in enumerate(raw_edges)]
    ids = {n["id"] for n in nodes}
    for i, e in enumerate(edges):
        for end in ("from", "to"):
            if e[end] not in ids:
                fail(f"{where}: edge {i} '{end}' refers to unknown node '{e[end]}'")
    edges = [e for e in edges if e["from"] in ids and e["to"] in ids]

    boxmap = {n["id"]: n["rect"] for n in nodes}
    obstacle_map = {n["id"]: n["rect"].inflate(4) for n in nodes}
    for ai, a in enumerate(annotations):
        obstacle_map[f"ann-{ai}"] = a["rect"].inflate(4)

    routed = route_all(edges, boxmap, obstacle_map)
    all_segs = [seg for _, pts, _ in routed for seg in path_segments(pts)]

    labels = []
    out_edges = []
    for e, pts, kind in routed:
        lw = edge_label_w(e["label"], columns)
        lr = None
        if lw:
            maxc = 13 if columns == 4 else 14
            if len(e["label"]) > maxc:
                fail(f"{where}: connector label '{e['label']}' is {len(e['label'])} characters; at most {maxc} in a {columns}-column grid")
            else:
                lr = place_label(pts, lw, 14, boxes, labels, all_segs)
                if lr is None:
                    fail(f"{where}: label '{e['label']}' on {e['from']} -> {e['to']} cannot be placed on open canvas - shorten it or free the cells beside the line")
                else:
                    labels.append(lr)
        out_edges.append((e, pts, kind, lr))

    if problems:
        raise SpecError("layout problems")

    # ---------------------------------------------------------- boundaries
    boundary_rects = {}
    boundary_svg = []
    for b in fig.get("boundaries", []) or []:
        if not isinstance(b, (list, tuple)) or len(b) < 3:
            raise SpecError(f"{where}: a boundary is [id, label, members[]]")
        bid, blabel, members = b[0], b[1], list(b[2])
        rects = [boxmap[m] for m in members if m in boxmap]
        for m in members:
            if m not in boxmap:
                fail(f"{where}: boundary '{bid}' member '{m}' is not a node")
        for a in annotations:
            if a["boundary"] == bid:
                rects.append(a["rect"])
        if not rects:
            continue
        x0 = min(x.x for x in rects)
        y0 = min(x.y for x in rects)
        x1 = max(x.r for x in rects)
        y1 = max(x.b for x in rects)
        r = Rect(x0, y0, x1 - x0, y1 - y0).inflate(10)
        for n in nodes:
            if n["id"] not in members and r.overlaps(n["rect"]):
                fail(f"{where}: boundary '{bid}' encloses non-member node '{n['id']}'")
        boundary_rects[bid] = r
        boundary_svg.append(f'<rect x="{r.x:g}" y="{r.y:g}" width="{r.w:g}" height="{r.h:g}" rx="10" fill="none" '
                            f'stroke="{SOFT}" stroke-width="1" stroke-dasharray="5 4"/>')
        boundary_svg.append(f'<text x="{r.x + 2:g}" y="{r.y - 8:g}" class="eyebrow" fill="{SOFT}">{esc(blabel)}</text>')
    if problems:
        raise SpecError("layout problems")

    # ---------------------------------------------------------- render
    pad = 24
    bottom = max([n["rect"].b for n in nodes] + [a["rect"].b for a in annotations] + [r.b for r in boundary_rects.values()])
    height = snap4(bottom + pad)

    body = list(boundary_svg)

    for e, pts, kind, lr in out_edges:
        col = COLORS.get(e["color"], MUTED)
        dash = ' stroke-dasharray="4 3"' if e["style"] == "dashed" else ""
        if notation == "erd":
            if e.get("card_from") or e.get("card_to"):
                start_m = f' marker-start="url(#{fig_id}-erd-start-{e["card_from"]})"' if e.get("card_from") else ""
                end_m = f' marker-end="url(#{fig_id}-erd-end-{e["card_to"]})"' if e.get("card_to") else ""
            else:
                start_m = f' marker-start="url(#{fig_id}-arrowstart-{e["color"]})"' if e["arrow"] in ("start", "both") else ""
                end_m = f' marker-end="url(#{fig_id}-arrow-{e["color"]})"' if e["arrow"] in ("end", "both") else ""
        else:
            start_m = f' marker-start="url(#{fig_id}-arrowstart-{e["color"]})"' if e["arrow"] in ("start", "both") else ""
            end_m = f' marker-end="url(#{fig_id}-arrow-{e["color"]})"' if e["arrow"] in ("end", "both") else ""
        body.append(f'<path d="{rounded_path(pts)}" fill="none" stroke="{col}" stroke-width="1.25"{dash}{start_m}{end_m} '
                    f'stroke-linejoin="round" stroke-linecap="round" data-edge="{esc(e["from"])}->{esc(e["to"])}"/>')

    for n in nodes:
        r = n["rect"]
        body.append(f'<rect x="{r.x:g}" y="{r.y:g}" width="{r.w:g}" height="{r.h:g}" rx="6" {TREAT.get(n["kind"], TREAT["step"])}/>')
        body.append(_node_text(n, r))

    for a in annotations:
        r = a["rect"]
        y0 = 14
        if a["title"]:
            body.append(f'<text x="{r.x + 8:g}" y="{r.y + 14:g}" class="eyebrow" fill="{SOFT}">{esc(a["title"])}</text>')
            y0 = 28
        else:
            y0 = 20
        for i, line in enumerate(a["lines"]):
            body.append(f'<text x="{r.x + 8:g}" y="{r.y + y0 + i * 12:g}" class="sub" fill="{MUTED}">· {esc(line)}</text>')

    for e, pts, kind, lr in out_edges:
        if lr is None:
            continue
        body.append(f'<rect x="{lr.x:g}" y="{lr.y:g}" width="{lr.w:g}" height="{lr.h:g}" fill="{PAPER}"/>')
        body.append(f'<text x="{lr.cx:g}" y="{lr.cy + 3:g}" class="label" fill="{COLORS.get(e["color"], MUTED)}" '
                    f'text-anchor="middle">{esc(e["label"])}</text>')

    legend = fig.get("legend") or {}
    kinds_used = []
    for n in nodes:
        if n["kind"] not in kinds_used:
            kinds_used.append(n["kind"])
    edges_used = []
    for e, pts, kind, lr in out_edges:
        k = edge_key(e)
        if k not in edges_used:
            edges_used.append(k)
    kinds_map = legend.get("kinds") or {}
    edges_map = legend.get("edges") or {}
    leg_items = []
    for k in kinds_used:
        label = kinds_map.get(k) or KIND_DEFAULT_LABEL.get(k, k)
        leg_items.append(f'<span class="lg-item"><span class="sw" style="{SWATCH.get(k, SWATCH["step"])}"></span>{esc(label)}</span>')
    for k in edges_used:
        label = edges_map.get(k) or EDGE_DEFAULT_LABEL.get(k, k)
        col = COLORS.get(k.split("-")[0], MUTED)
        dash = ' stroke-dasharray="3 2"' if k.endswith("dashed") else ""
        leg_items.append(f'<span class="lg-item"><svg width="22" height="8" aria-hidden="true"><line x1="0" y1="4" x2="22" y2="4" '
                         f'stroke="{col}" stroke-width="1.25"{dash}/></svg>{esc(label)}</span>')
    if notation == "erd":
        crow = (
            f'<svg width="28" height="12" aria-hidden="true">'
            f'<line x1="0" y1="6" x2="12" y2="6" stroke="{MUTED}" stroke-width="1.25"/>'
            f'<path d="M16,6 L28,1 M16,6 L28,11" fill="none" stroke="{MUTED}" stroke-width="1.25"/>'
            f'<path d="M12,1 V11" fill="none" stroke="{MUTED}" stroke-width="1.25"/>'
            f'</svg>'
        )
        leg_items.append(f'<span class="lg-item">{crow}Crow\'s foot: one / many</span>')
        opt = (
            f'<svg width="28" height="12" aria-hidden="true">'
            f'<circle cx="6" cy="6" r="3.5" fill="{PAPER}" stroke="{MUTED}" stroke-width="1.25"/>'
            f'<path d="M14,1 V11" fill="none" stroke="{MUTED}" stroke-width="1.25"/>'
            f'</svg>'
        )
        leg_items.append(f'<span class="lg-item">{opt}Circle: optional</span>')
    if boundary_rects:
        leg_items.append(f'<span class="lg-item"><span class="sw" style="background:none;border:1px dashed {SOFT}"></span>'
                         f'{esc(legend.get("boundary") or "Group")}</span>')

    svg = (f'<svg class="fig" viewBox="0 0 {W} {height}" role="img" aria-labelledby="{fig_id}-t" '
           f'xmlns="http://www.w3.org/2000/svg">'
           f'<title id="{fig_id}-t">{esc(fig.get("title", fig.get("heading", ""))[:60])}</title>'
           f'<desc>{esc(fig.get("desc", ""))}</desc>'
           f'<defs>{"".join(arrow_markers(fig_id))}{"".join(erd_markers(fig_id)) if notation == "erd" else ""}</defs>'
           + "".join(body) + '</svg>')
    return svg, leg_items


SWATCH = {
    "external": f"background:rgba(45,49,66,0.03);border:1px solid rgba(45,49,66,0.30)",
    "person": "background:rgba(110,91,99,0.10);border:1px solid #8a7680",
    "step": "background:#fffdfb;border:1px solid #231a20",
    "focal": "background:rgba(140,29,64,0.10);border:1px solid #8c1d40",
    "store": "background:rgba(35,26,32,0.05);border:1px solid #6e5b63",
    "optional": f"background:rgba(45,49,66,0.02);border:1px dashed rgba(45,49,66,0.20)",
}


def _node_lines(n, where, box_w, box_h):
    raw = n["raw"]
    nid = n["id"]
    eyebrow = raw.get("eyebrow") or ""
    name = raw.get("name") or ""
    key = raw.get("key") or ""
    sub = as_lines(raw.get("sub"))
    modes = as_lines(raw.get("modes"))
    room = box_w - 24
    name_max = int(room / NAME_CW)
    sub_max = int(room / SUB_CW)
    eye_max = int(room / EYE_CW)
    key_max = int(room / KEY_CW)
    if len(name) > name_max:
        fail(f"{where}: node '{nid}' name '{name}' is {len(name)} characters; at most {name_max}")
    if eyebrow and len(eyebrow) > eye_max:
        fail(f"{where}: node '{nid}' eyebrow '{eyebrow}' is {len(eyebrow)} characters; at most {eye_max}")
    if key and len(key) > key_max:
        fail(f"{where}: node '{nid}' key '{key}' is {len(key)} characters; at most {key_max}")
    for s in sub + modes:
        if len(s) > sub_max:
            fail(f"{where}: node '{nid}' line '{s}' is {len(s)} characters; at most {sub_max}")
    lines = []
    if eyebrow:
        lines.append(("eyebrow", eyebrow))
    lines.append(("name", name))
    if key:
        lines.append(("key", key))
    for s in sub:
        lines.append(("sub", s))
    for m in modes:
        lines.append(("mode", m))
    below = len(lines) - (2 if eyebrow else 1)
    cap = 2 if n["rowspan"] == 1 else int((box_h - 37) / 11.5)
    if below > cap:
        fail(f"{where}: node '{nid}' has {below} text lines below the name; height fits {cap} - use rowspan 2 or fewer lines")
    return lines


def _node_text(n, r):
    valign = n["raw"].get("valign", "middle")
    lines = n["lines"]
    heights = {"eyebrow": 11, "name": 14, "key": 11.5, "sub": 11.5, "mode": 11.5}
    total = sum(heights[k] for k, _ in lines)
    y = r.y + 16 if valign == "top" else r.cy - total / 2 + 10
    out = []
    for kind, text in lines:
        cls = {"eyebrow": "eyebrow", "name": "name", "key": "key", "mode": "mode", "sub": "sub"}[kind]
        fill = {"eyebrow": SOFT, "name": INK, "key": INK, "mode": MUTED, "sub": MUTED}[kind]
        out.append(f'<text x="{r.x + 10:g}" y="{y:g}" class="{cls}" fill="{fill}">{esc(text)}</text>')
        y += heights[kind]
    return "".join(out)


# ---------------------------------------------------------------- stack figure
def build_stack(fig, fig_id):
    where = f"figure '{fig_id}'"
    layers = need(fig, "layers", where)
    if len(layers) > 8:
        fail(f"{where}: {len(layers)} layers, at most 8")
    if not layers:
        raise SpecError(f"{where}: no layers")
    W_ = W
    top_pad = 20
    layer_h = 92
    gap = 12
    body = []
    y = top_pad
    for i, layer in enumerate(layers):
        name = layer.get("name", "")
        desc = layer.get("desc", "")
        items = layer.get("items", []) or []
        if len(items) > 4:
            fail(f"{where}: layer '{name}' has {len(items)} items, at most 4")
        if len(name) > 22:
            fail(f"{where}: layer name '{name}' is {len(name)} characters; at most 22")
        if len(desc) > 39:
            fail(f"{where}: layer desc '{desc}' is {len(desc)} characters; at most 39")
        kind = layer.get("kind", "step")
        if kind not in TREAT:
            fail(f"{where}: layer '{name}' kind '{kind}' is not one of {', '.join(TREAT)}")
        body.append(f'<rect x="24" y="{y}" width="{W_ - 48}" height="{layer_h}" rx="6" {TREAT.get(kind, TREAT["step"])}/>')
        body.append(f'<text x="40" y="{y + 26}" class="name" fill="{INK}">{esc(name)}</text>')
        body.append(f'<text x="40" y="{y + 42}" class="sub" fill="{MUTED}">{esc(desc)}</text>')
        ix = 40
        for item in items:
            if isinstance(item, str):
                item = {"name": item}
            nm, ver, role = item.get("name", ""), item.get("version", ""), item.get("role", "")
            label = f"{nm} {ver}".strip()
            if len(label) > 22:
                fail(f"{where}: item '{label}' is {len(label)} characters; at most about 22")
            if role and len(role) > 34:
                fail(f"{where}: item role '{role}' is {len(role)} characters; at most 34")
            iw = max(len(label) * ITEM_CW, len(role) * SUB_CW) + 18
            body.append(f'<rect x="{ix:.0f}" y="{y + 52}" width="{iw:.0f}" height="30" rx="4" fill="#fffdfb" stroke="{CHIP_STROKE}"/>')
            body.append(f'<text x="{ix + 8:.0f}" y="{y + 66}" class="key" fill="{INK}">{esc(nm)}'
                        + (f' <tspan fill="{SOFT}">{esc(ver)}</tspan>' if ver else '') + '</text>')
            if role:
                body.append(f'<text x="{ix + 8:.0f}" y="{y + 77}" class="sub" fill="{MUTED}">{esc(role)}</text>')
            ix += iw + 10
            if ix > W_ - 32:
                fail(f"{where}: items in layer '{name}' do not fit on one row - shorten them")
                break
        y += layer_h + gap
    height = y - gap + top_pad
    svg = (f'<svg class="fig" viewBox="0 0 {W_} {height}" role="img" aria-labelledby="{fig_id}-t" '
           f'xmlns="http://www.w3.org/2000/svg">'
           f'<title id="{fig_id}-t">{esc(fig.get("title", fig.get("heading", ""))[:60])}</title>'
           f'<desc>{esc(fig.get("desc", ""))}</desc>' + "".join(body) + '</svg>')
    return svg, []


# ---------------------------------------------------------------- page rendering
def placeholder(text):
    """Highlight [square brackets] placeholders; everything else is plain escaped text."""
    t = esc(text)
    return re.sub(r"\[([^\]]+)\]", lambda m: f'<span class="ph">{m.group(0)}</span>', t)


def render_bullets(items):
    if not items:
        return ""
    out = ["<ul>"]
    for it in items:
        if isinstance(it, dict):
            lead = f"<strong>{placeholder(it.get('lead', ''))}</strong> " if it.get("lead") else ""
            out.append(f"<li>{lead}{placeholder(it.get('text', ''))}</li>")
        else:
            out.append(f"<li>{placeholder(it)}</li>")
    out.append("</ul>")
    return "".join(out)


def render_table(tbl):
    if not tbl:
        return ""
    cols = tbl.get("columns", [])
    rows = tbl.get("rows", [])
    out = ['<div class="table-wrap"><table class="grid-table"><thead><tr>']
    out += [f'<th scope="col">{placeholder(c)}</th>' for c in cols]
    out.append("</tr></thead><tbody>")
    for r in rows:
        cells = []
        for i, c in enumerate(r):
            label = cols[i] if i < len(cols) else ""
            cells.append(f'<td data-label="{esc(label)}">{placeholder(str(c))}</td>')
        out.append("<tr>" + "".join(cells) + "</tr>")
    out.append("</tbody></table></div>")
    return "".join(out)


def render_sections(sections):
    out = []
    for s in sections or []:
        out.append(f'<h3>{placeholder(s.get("heading", ""))}</h3>')
        for p in s.get("paragraphs", []) or []:
            out.append(f"<p>{placeholder(p)}</p>")
        out.append(render_table(s.get("table")))
        out.append(render_bullets(s.get("bullets")))
        for a in s.get("after", []) or []:
            out.append(f"<p>{placeholder(a)}</p>")
    return "".join(out)


def section_name(raw, default):
    """Plain section name without any leading letter prefix."""
    name = (raw or "").strip() or default
    name = re.sub(r"^[A-Za-z]\s*[·:.\-–—]\s*", "", name).strip()
    return name or default


def section_letter(i):
    return chr(ord("A") + i)


def view_head(letter_, name, heading):
    return (f'<div class="view-head"><span class="view-letter" aria-hidden="true">{letter_}</span><div>'
            f'<div class="fig-eyebrow">{letter_} · {placeholder(name)}</div>'
            f'<h2>{placeholder(heading)}</h2></div></div>')


def render_figure(fig, slug, index, name=None, letter_=None):
    fig_id = f"{slug}-fig-{index}"
    ftype = fig.get("type", "grid")
    if ftype == "stack":
        svg, legend = build_stack(fig, fig_id)
    elif ftype == "grid":
        svg, legend = build_grid(fig, slug, fig_id)
    else:
        raise SpecError(f"figure '{fig.get('id', index)}': type must be 'grid' or 'stack'")
    out = [f'<section class="view" id="sec-{letter_}"><figure id="{fig_id}">' if letter_ else f'<figure id="{fig_id}">']
    if letter_:
        out.append(view_head(letter_, name or fig.get("eyebrow", ""), fig.get("heading", "")))
    else:
        if fig.get("eyebrow"):
            out.append(f'<div class="fig-eyebrow">{placeholder(fig.get("eyebrow", ""))}</div>')
        out.append(f'<h3>{placeholder(fig.get("heading", ""))}</h3>')
    out.append(f'<div class="fig-scroll">{svg}</div>')
    out.append('<p class="fig-hint">Swipe sideways to see the full figure.</p>')
    if legend:
        out.append('<div class="legend">' + "".join(legend) + "</div>")
    caps = fig.get("caption") or []
    if isinstance(caps, str):
        caps = [caps]
    if caps:
        out.append('<figcaption>' + "".join(f"<p>{placeholder(c)}</p>" for c in caps) + "</figcaption>")
    out.append("</figure></section>" if letter_ else "</figure>")
    return "".join(out)


def render_control(dc):
    rows = [
        ("Document title", dc.get("document_title")),
        ("Document ID", dc.get("document_id")),
        ("Version and status", f"{dc.get('version', '')} · {dc.get('status', '')}".strip(" ·")),
        ("Classification", dc.get("classification")),
        ("Prepared by", dc.get("prepared_by")),
        ("Owner", dc.get("owner")),
        ("Reviewers", dc.get("reviewers")),
        ("Approver", dc.get("approver")),
        ("Distribution", dc.get("distribution")),
        ("Source repository", dc.get("repository")),
        ("Ref", dc.get("ref")),
        ("Commit", dc.get("commit")),
        ("Snapshot date", dc.get("snapshot_date")),
        ("Generated on", dc.get("generated_on")),
        ("Generated with", dc.get("generated_with")),
        ("Next review", dc.get("next_review")),
    ]
    out = ['<section class="control-page" id="document-control"><h2>Document control</h2>']
    out.append('<div class="table-wrap"><table class="control"><tbody>')
    for k, v in rows:
        if v is None or v == "":
            continue
        out.append(f'<tr><th scope="row">{esc(k)}</th><td>{placeholder(v)}</td></tr>')
    out.append("</tbody></table></div>")
    hist = dc.get("history") or []
    if hist:
        out.append('<h3>History</h3><div class="table-wrap"><table class="grid-table"><thead><tr><th scope="col">Version</th><th scope="col">Date</th><th scope="col">Author</th><th scope="col">Change</th></tr></thead><tbody>')
        for h in hist:
            labels = (("Version", "version"), ("Date", "date"), ("Author", "author"), ("Change", "change"))
            out.append("<tr>" + "".join(
                f'<td data-label="{lab}">{placeholder(str(h.get(key, "")))}</td>' for lab, key in labels
            ) + "</tr>")
        out.append("</tbody></table></div>")
    if dc.get("approvals"):
        out.append('<h3>Approvals</h3><div class="table-wrap"><table class="grid-table"><caption>Approvals</caption><thead><tr><th scope="col">Role</th><th scope="col">Name</th><th scope="col">Date</th><th scope="col">Decision</th></tr></thead><tbody>')
        for a in dc["approvals"]:
            labels = (("Role", "role"), ("Name", "name"), ("Date", "date"), ("Decision", "decision"))
            out.append("<tr>" + "".join(
                f'<td data-label="{lab}">{placeholder(str(a.get(key, "")))}</td>' for lab, key in labels
            ) + "</tr>")
        out.append("</tbody></table></div>")
    out.append(render_bullets(dc.get("notes")))
    out.append("</section>")
    return "".join(out)


def render_summary(s, letter_=None, name=None):
    cls = "summary" if not letter_ else "view summary"
    sid = f' id="sec-{letter_}"' if letter_ else ' id="summary"'
    out = [f'<section class="{cls}"{sid}>']
    if letter_:
        out.append(view_head(letter_, name or section_name(s.get("eyebrow"), "At a glance"), s.get("heading", "At a glance")))
    else:
        if s.get("eyebrow"):
            out.append(f'<div class="eyebrow">{placeholder(s["eyebrow"])}</div>')
        out.append(f'<h2>{placeholder(s.get("heading", "At a glance"))}</h2>')
    for p in s.get("paragraphs", []) or []:
        out.append(f"<p>{placeholder(p)}</p>")
    out.append(render_table(s.get("table")))
    out.append(render_bullets(s.get("bullets")))
    out.append(render_sections(s.get("sections")))
    out.append("</section>")
    return "".join(out)


def render_authentication(a, slug, letter_=None, name=None):
    out = [f'<section class="view auth" id="sec-{letter_ or "D"}">']
    out.append(view_head(letter_ or "D", name or section_name(a.get("eyebrow"), "Authentication"),
                         a.get("heading", "Authentication")))
    for p in a.get("paragraphs", []) or []:
        out.append(f"<p>{placeholder(p)}</p>")
    out.append(render_table(a.get("table")))
    out.append(render_bullets(a.get("bullets")))
    out.append(render_sections(a.get("sections")))
    if a.get("figure"):
        out.append(render_figure(a["figure"], slug, "auth"))
    out.append("</section>")
    return "".join(out)


def render_appendix(a, slug, index, letter_=None, name=None):
    cls = "view appendix" if letter_ else "appendix"
    sid = f' id="sec-{letter_}"' if letter_ else ""
    out = [f'<section class="{cls}"{sid}>']
    if letter_:
        out.append(view_head(letter_, name or section_name(a.get("eyebrow"), "Framework"), a.get("heading", "")))
    else:
        out.append(f'<div class="eyebrow">{placeholder(a.get("eyebrow", ""))}</div>')
        out.append(f'<h2>{placeholder(a.get("heading", ""))}</h2>')
    for p in a.get("intro", []) or []:
        out.append(f"<p>{placeholder(p)}</p>")
    if a.get("figure"):
        out.append(render_figure(a["figure"], slug, f"a{index}"))
    out.append(render_sections(a.get("sections")))
    out.append("</section>")
    return "".join(out)


CSS = """
:root{--paper:#f6f1ea;--ink:#231a20;--muted:#6e5b63;--soft:#8a7680;--accent:#8c1d40;--accent-ink:#6b1530;--link:#2f4b7c;--rule:rgba(35,26,32,.12)}
*{box-sizing:border-box}
html{background:var(--paper)}
body{margin:0;color:var(--ink);font-family:"Source Sans 3",ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif;font-size:14px;line-height:1.55;background:var(--paper)}
.skip{position:absolute;left:-999px;top:8px;background:#fffdfb;color:var(--ink);padding:6px 10px;z-index:2}
.skip:focus{left:8px}
.banner{background:var(--ink);color:var(--paper);font-family:"JetBrains Mono",ui-monospace,Menlo,monospace;font-size:11px;letter-spacing:.12em;text-transform:uppercase;padding:8px 28px;display:flex;gap:24px;justify-content:space-between;flex-wrap:wrap}
.page{max-width:1096px;margin:0 auto;padding:36px 28px 80px;width:100%}
.titleblock{padding:28px 0 22px;border-bottom:1px solid var(--rule)}
.eyebrow,.fig-eyebrow{font-family:"JetBrains Mono",ui-monospace,Menlo,monospace;font-size:11px;letter-spacing:.12em;text-transform:uppercase;color:var(--soft)}
h1{font-family:"Source Serif 4",Georgia,serif;font-weight:400;font-size:1.75rem;line-height:1.15;margin:10px 0 6px;letter-spacing:-.01em}
h2{font-family:"Source Sans 3",system-ui,sans-serif;font-weight:600;font-size:17px;letter-spacing:-.005em;margin:4px 0 14px}
h3{font-family:"Source Sans 3",system-ui,sans-serif;font-weight:600;font-size:14px;margin:22px 0 8px}
p{margin:0 0 10px;color:var(--ink)}
.subtitle{color:var(--muted);font-size:14px;max-width:680px;overflow-wrap:anywhere}
.toc{margin:22px 0 0;padding:14px 0 0}
.toc ol{margin:8px 0 0;padding-left:20px;columns:2;column-gap:32px}
.toc li{margin:0 0 4px;break-inside:avoid}
.toc a{color:var(--link);text-decoration:none}
.toc a:hover{text-decoration:underline}
.control-page{margin:30px 0 6px;padding:22px 24px;border:1px solid var(--rule);border-radius:6px;background:#fffdfb}
.control-page h2{margin:0 0 8px;font-size:15px}
.control{width:100%;border-collapse:collapse;margin-top:10px;table-layout:fixed}
.control th{text-align:left;font-weight:500;color:var(--soft);font-size:11px;font-family:"JetBrains Mono",ui-monospace,monospace;letter-spacing:.08em;text-transform:uppercase;padding:6px 16px 6px 0;vertical-align:top;width:190px}
.control td{padding:6px 0;border-bottom:1px solid var(--rule);color:var(--ink);overflow-wrap:anywhere;word-break:break-word}
.control tr:last-child td{border-bottom:0}
.view{margin-top:52px;padding-top:22px;border-top:1px solid var(--rule)}
.view-head{display:flex;align-items:baseline;gap:14px;margin:0 0 12px}
.view-letter{font-family:"Source Serif 4",Georgia,serif;font-size:30px;line-height:1;color:var(--soft);min-width:24px}
.view-head .fig-eyebrow{margin-bottom:4px}
.view-head h2{margin:2px 0 0}
.auth .view-head{margin-bottom:14px}
.summary{}
figure{margin:0 0 44px;padding:0}
.auth figure,.appendix figure{margin-top:26px}
.view > figure:last-child{margin-bottom:0}
figcaption{margin-top:12px;max-width:720px}
figcaption p{color:var(--muted);font-size:13px;margin-bottom:6px}
.fig-scroll{width:100%;overflow-x:auto;-webkit-overflow-scrolling:touch;max-width:100%;min-width:0}
svg.fig{width:100%;min-width:__FIG_MIN__px;height:auto;display:block;background:var(--paper);margin-top:14px}
.fig-hint{display:none;margin:8px 0 0;color:var(--soft);font-size:12px}
.legend{display:flex;flex-wrap:wrap;gap:8px 22px;margin-top:10px;padding-top:10px;border-top:1px solid var(--rule);font-size:11px;color:var(--muted);font-family:"JetBrains Mono",ui-monospace,monospace;letter-spacing:.04em;text-transform:uppercase}
.lg-item{display:inline-flex;align-items:center;gap:7px}
.sw{display:inline-block;width:14px;height:10px;border-radius:2px}
text{font-family:"Source Sans 3",system-ui,sans-serif}
text.eyebrow{font-family:"JetBrains Mono",ui-monospace,monospace;font-size:7.5px;letter-spacing:.12em}
text.name{font-size:12px;font-weight:600}
text.sub{font-size:9px}
text.key,text.mode{font-family:"JetBrains Mono",ui-monospace,monospace;font-size:8px}
text.label{font-family:"JetBrains Mono",ui-monospace,monospace;font-size:8px;letter-spacing:.08em}
.table-wrap{overflow-x:auto;-webkit-overflow-scrolling:touch;max-width:100%;min-width:0}
table.grid-table{width:100%;border-collapse:collapse;margin:12px 0 16px;font-size:13px}
table.grid-table caption{caption-side:top;text-align:left;font-weight:600;font-size:13px;margin:0 0 8px;color:var(--ink)}
table.grid-table th{text-align:left;font-weight:600;font-size:11px;text-transform:uppercase;letter-spacing:.08em;color:var(--soft);padding:6px 12px 6px 0;border-bottom:1px solid var(--rule)}
table.grid-table td{padding:8px 12px 8px 0;border-bottom:1px solid var(--rule);vertical-align:top}
ul{margin:6px 0 14px;padding-left:18px}
li{margin-bottom:5px}
.ph{background:rgba(140,29,64,.10);color:var(--accent-ink);border-bottom:1px dashed var(--accent);padding:0 2px;border-radius:2px}
.aside{font-family:"Source Serif 4",Georgia,serif;font-style:italic;font-size:15px;color:var(--muted);margin:40px 0;padding:0 0 0 18px;border-left:2px solid var(--accent)}
.appendix{margin-top:0;padding-top:0}
footer{margin-top:60px;padding-top:18px;border-top:1px solid var(--rule);color:var(--muted);font-size:12px}
footer a{color:var(--link)}
@media screen and (max-width:720px){
html,body{overflow-x:hidden}
.banner{padding:8px 16px;font-size:10px;letter-spacing:.08em;gap:6px}
.page,main,section,figure,.view{padding-left:0;max-width:100%;min-width:0}
.page{padding:20px 16px 56px}
.titleblock{padding:20px 0 16px}
.toc ol{columns:1}
.control-page{padding:16px}
.control,.control tbody,.control tr,.control th,.control td{display:block;width:100%}
.control th{padding:8px 0 0;letter-spacing:.06em}
.control td{padding:2px 0 8px}
.view{margin-top:36px}
.fig-scroll,.table-wrap{width:100%;max-width:100%;overflow-x:auto}
.fig-hint{display:block}
table.grid-table{min-width:0;width:100%;margin-top:8px}
table.grid-table thead{position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip:rect(0,0,0,0);white-space:nowrap;border:0}
table.grid-table,table.grid-table tbody,table.grid-table tr,table.grid-table td{display:block;width:100%}
table.grid-table tr{padding:10px 0;border-bottom:1px solid var(--rule)}
table.grid-table td{padding:2px 0 8px;border-bottom:0;overflow-wrap:anywhere}
table.grid-table td::before{content:attr(data-label);display:block;font-weight:600;font-size:11px;text-transform:uppercase;letter-spacing:.08em;color:var(--soft);margin:0 0 2px}
table.grid-table tr:last-child{border-bottom:0}
figcaption,figcaption p{max-width:100%}
}
@media print{
.skip,.toc,.fig-hint{display:none}
.banner,.control-page,svg.fig,.ph{-webkit-print-color-adjust:exact;print-color-adjust:exact}
.banner{letter-spacing:.06em;font-size:10px;gap:12px;padding:6px 0}
.page{max-width:none;padding:0}
.titleblock{padding:12px 0 10px}
.control-page{break-after:page;margin:14px 0 0;padding:12px 14px}
.control th,.control td{padding:3px 0}
.control-page h3{margin:10px 0 4px}
.control-page ul{margin:4px 0 0}
.view{break-before:page}
.view:first-of-type{break-before:auto}
h2,h3{break-after:avoid}
figure,table,.table-wrap{break-inside:avoid}
.fig-scroll{overflow:visible}
svg.fig{min-width:0;width:100%;max-width:100%}
}
@page{size:A4;margin:12mm}
""".replace("__FIG_MIN__", str(W))


def build(spec):
    if not isinstance(spec, dict):
        raise SpecError("spec must be a JSON object")
    meta = need(spec, "meta", "spec", dict)
    slug = meta.get("slug", "profile")
    if not re.fullmatch(r"[A-Za-z0-9-]{1,24}", slug):
        fail(f"meta.slug '{slug}' must be letters, digits and dashes, 24 characters at most")
    for k in ("eyebrow", "title", "subtitle", "page_title"):
        if k not in meta:
            fail(f"meta: missing '{k}'")
    dc = need(spec, "document_control", "spec", dict)
    for k in ("version", "status", "classification", "prepared_by", "repository", "snapshot_date", "history"):
        if k not in dc:
            fail(f"document_control: missing required '{k}'")
    footer = need(spec, "footer", "spec", dict)
    for link in footer.get("links", []) or []:
        url = link.get("url", "")
        if not url.startswith("https://"):
            fail(f"footer: link '{url}' must be an https:// public page")

    figures = spec.get("figures") or []
    if not figures:
        fail("spec: 'figures' is empty")
    ids = [f.get("id") for f in figures]
    if len(ids) != len(set(ids)):
        fail("spec: figure ids must be unique on the page")
    roles = [f.get("role") for f in figures]
    for r in ("workflow", "stack", "dfd", "erd"):
        n = roles.count(r)
        if n == 0:
            fail(f"spec: missing required '{r}' figure (set \"role\": \"{r}\")")
        elif n > 1:
            fail(f"spec: {n} figures with role '{r}'; exactly one is required")
    for f in figures:
        for k in ("id", "heading", "title", "desc"):
            if not f.get(k):
                fail(f"figure '{f.get('id', '?')}': missing '{k}'")
        if len(f.get("title", "")) > 60:
            fail(f"figure '{f.get('id', '?')}': title is {len(f['title'])} characters; at most 60")
        r = f.get("role")
        if r not in ("workflow", "stack", "dfd", "erd", "extra"):
            fail(f"figure '{f.get('id', '?')}': role must be workflow, stack, dfd, erd or extra")
        ftype = f.get("type", "grid")
        if r == "stack" and ftype != "stack":
            fail(f"figure '{f.get('id', '?')}': role 'stack' needs type 'stack'")
        if r in ("workflow", "dfd", "erd") and ftype != "grid":
            fail(f"figure '{f.get('id', '?')}': role '{r}' needs type 'grid'")
        if r == "erd" and f.get("notation") != "erd":
            fail(f"figure '{f.get('id', '?')}': the ERD must set \"notation\": \"erd\"")

    auth = spec.get("authentication")
    if not isinstance(auth, dict):
        fail("spec: missing required 'authentication' section")
    else:
        if not auth.get("heading"):
            fail("authentication: missing 'heading'")
        if not (auth.get("paragraphs") or auth.get("table") or auth.get("bullets")):
            fail("authentication: needs paragraphs, a table or bullets saying what is used and how")
        af = auth.get("figure")
        if af is not None:
            for k in ("id", "heading", "title", "desc"):
                if not af.get(k):
                    fail(f"authentication figure: missing '{k}'")
            if len(af.get("title", "")) > 60:
                fail(f"authentication figure: title is {len(af['title'])} characters; at most 60")

    if problems:
        raise SpecError("spec problems")

    by_role = {}
    for f in figures:
        by_role.setdefault(f.get("role"), f)
    extras = [f for f in figures if f.get("role") not in ("workflow", "stack", "dfd", "erd")]
    ordered = []
    if spec.get("summary"):
        ordered.append(("summary", spec["summary"]))
    ordered.append(("figure", by_role.get("workflow")))
    ordered.append(("figure", by_role.get("stack")))
    ordered.append(("auth", auth))
    ordered.append(("figure", by_role.get("dfd")))
    ordered.append(("figure", by_role.get("erd")))
    for f in extras:
        ordered.append(("figure", f))
    for a in spec.get("appendices") or []:
        ordered.append(("appendix", a))

    default_names = {"workflow": "Workflow", "stack": "Tech stack", "dfd": "DFD level 0",
                     "erd": "ERD level 0", "extra": "Figure"}
    sections_html = []
    aside_done = False
    for i, (kind, obj) in enumerate(ordered):
        L = section_letter(i)
        if kind == "summary":
            sections_html.append(render_summary(obj, L, section_name(obj.get("eyebrow"), "At a glance")))
        elif kind == "figure":
            r = obj.get("role")
            idx = r if r in ("workflow", "stack", "dfd", "erd") else f"x{i}"
            sections_html.append(render_figure(obj, slug, idx, name=section_name(obj.get("eyebrow"), default_names.get(r, "Figure")), letter_=L))
        elif kind == "auth":
            sections_html.append(render_authentication(obj, slug, L, section_name(obj.get("eyebrow"), "Authentication")))
        else:
            if spec.get("aside") and not aside_done:
                sections_html.append(f'<p class="aside">{placeholder(spec["aside"])}</p>')
                aside_done = True
            sections_html.append(render_appendix(obj, slug, i + 1, L, section_name(obj.get("eyebrow"), "Framework")))
    if spec.get("aside") and not aside_done:
        sections_html.append(f'<p class="aside">{placeholder(spec["aside"])}</p>')
    if problems:
        raise SpecError("layout problems")

    banner = f'{esc(dc.get("classification", ""))} · v{esc(dc.get("version", ""))} · {esc(dc.get("status", ""))}'
    toc = ['<nav class="toc" aria-label="Contents"><div class="eyebrow">Contents</div><ol>']
    for i, (kind, obj) in enumerate(ordered):
        L = section_letter(i)
        if kind == "summary":
            label = section_name(obj.get("eyebrow"), "At a glance")
        elif kind == "figure":
            label = section_name(obj.get("eyebrow"), default_names.get(obj.get("role"), "Figure"))
        elif kind == "auth":
            label = section_name(obj.get("eyebrow"), "Authentication")
        else:
            label = section_name(obj.get("eyebrow"), "Framework")
        toc.append(f'<li><a href="#sec-{L}">{L} · {esc(label)}</a></li>')
    toc.append("</ol></nav>")
    parts = [f'<a class="skip" href="#sec-A">Skip to summary</a>',
             f'<div class="banner"><span>{banner}</span><span>{esc(meta.get("eyebrow", ""))}</span></div>',
             '<main class="page">',
             f'<header class="titleblock"><div class="eyebrow">{placeholder(meta.get("eyebrow", ""))}</div>'
             f'<h1>{placeholder(meta.get("title", ""))}</h1>'
             f'<p class="subtitle">{placeholder(meta.get("subtitle", ""))}</p>'
             + "".join(toc) + '</header>',
             render_control(dc)]
    parts.extend(sections_html)
    foot = ['<footer><p><strong>Sources.</strong> ' + placeholder(footer.get("sources", "")) + '</p>']
    if footer.get("links"):
        foot.append("<p>" + " · ".join(f'<a href="{esc(l.get("url", ""))}">{esc(l.get("text", l.get("url", "")))}</a>' for l in footer["links"]) + "</p>")
    if footer.get("drawn"):
        foot.append(f'<p>{placeholder(footer["drawn"])}</p>')
    foot.append("</footer></main>")
    parts.append("".join(foot))
    html = ('<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{esc(meta.get("page_title", meta.get("title", "Repository profile")))}</title>'
            '<link rel="preconnect" href="https://fonts.googleapis.com">'
            '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Source+Serif+4:ital,opsz,wght@0,8..60,400;0,8..60,600;1,8..60,400&family=Source+Sans+3:wght@400;600&family=JetBrains+Mono:wght@400;600&display=swap">'
            f'<style>{CSS}</style></head><body>' + "".join(parts) + '</body></html>')
    return pretty_html(html)


def pretty_html(html):
    """Insert line breaks around block tags so the built page is inspectable."""
    block = r"html|head|body|header|main|nav|footer|section|figure|figcaption|table|thead|tbody|tr|ul|ol|div|h1|h2|h3|p|style|caption"
    html = re.sub(rf"</?({block})\b", lambda m: "\n" + m.group(0), html)
    html = re.sub(r"<(svg|defs|marker|path|rect|text|title|desc|tspan|circle|line)\b",
                  lambda m: "\n" + m.group(0), html)
    html = re.sub(r"</(svg|defs|marker|text|title|desc)>", lambda m: m.group(0) + "\n", html)
    html = re.sub(r"\n{3,}", "\n\n", html)
    return html.strip() + "\n"


def main():
    ap = argparse.ArgumentParser(description="Build one self-contained HTML repository profile from profile.json")
    ap.add_argument("spec")
    ap.add_argument("out")
    args = ap.parse_args()
    try:
        with open(args.spec, encoding="utf-8") as fh:
            spec = json.load(fh)
    except (OSError, ValueError) as exc:
        print(f"build_profile: cannot read spec: {exc}", file=sys.stderr)
        return 2
    try:
        html = build(spec)
    except SpecError as exc:
        for p in problems:
            print(" - " + p, file=sys.stderr)
        print(f"build_profile: {exc}", file=sys.stderr)
        return 1
    with open(args.out, "w", encoding="utf-8") as fh:
        fh.write(html)
    print(f"built {args.out} ({len(html)} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
