#!/usr/bin/env python3
"""verify_geometry.py - independent geometry and accessibility check of a built profile page.

Usage:

    python verify_geometry.py out.html

Reads every <svg class="fig"> in the page and checks the rules the design system states:
orthogonal connectors only, no connector through or along a box, no overlapping or too-close
parallel runs, attach points at least 16px apart, labels on opaque masks clear of boxes and
lines, budgets (9 nodes, 12 connectors, 2 accent elements), text that fits its box, and
role="img" with a <title> (first child, <= 60 chars) and <desc> on every SVG.

Exit 0 = every check passed; 1 = problems found (listed); 2 = bad input.
Standard library only.
"""

import re
import sys
import xml.etree.ElementTree as ET

PAPER = "#f6f1ea"
ACCENT = "#8c1d40"
NAME_CW, SUB_CW, EYE_CW, KEY_CW, LAB_CW = 7.2, 4.7, 5.4, 5.3, 5.44
MAX_NODES, MAX_EDGES, MAX_ACCENT = 9, 12, 2
NS = "{http://www.w3.org/2000/svg}"


def local(tag):
    return tag.split("}", 1)[-1] if "}" in tag else tag


def num(v, default=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def parse_path(d):
    """Rounded orthogonal path -> list of polyline points."""
    toks = re.findall(r"[MLQ]|-?\d+(?:\.\d+)?", d)
    pts = []
    i = 0
    while i < len(toks):
        t = toks[i]
        if t == "M" or t == "L":
            pts.append((float(toks[i + 1]), float(toks[i + 2])))
            i += 3
        elif t == "Q":
            pts.append((float(toks[i + 1]), float(toks[i + 2])))
            pts.append((float(toks[i + 3]), float(toks[i + 4])))
            i += 5
        else:
            i += 1
    return pts


def seg_hits_rect(p, q, r):
    (x1, y1), (x2, y2) = p, q
    if abs(y1 - y2) < 0.01:
        if not (r["y"] < y1 < r["y"] + r["h"]):
            return False
        lo, hi = sorted((x1, x2))
        return lo < r["x"] + r["w"] and hi > r["x"]
    if not (r["x"] < x1 < r["x"] + r["w"]):
        return False
    lo, hi = sorted((y1, y2))
    return lo < r["y"] + r["h"] and hi > r["y"]


def runs_along(p, q, r, eps=0.5):
    if abs(p[1] - q[1]) < eps:
        y = p[1]
        if abs(y - r["y"]) < eps or abs(y - (r["y"] + r["h"])) < eps:
            lo, hi = sorted((p[0], q[0]))
            return lo < r["x"] + r["w"] - eps and hi > r["x"] + eps
    if abs(p[0] - q[0]) < eps:
        x = p[0]
        if abs(x - r["x"]) < eps or abs(x - (r["x"] + r["w"])) < eps:
            lo, hi = sorted((p[1], q[1]))
            return lo < r["y"] + r["h"] - eps and hi > r["y"] + eps
    return False


def seg_intersects(p, q, tp, tq, eps=0.01):
    h1, h2 = abs(p[1] - q[1]) < eps, abs(tp[1] - tq[1]) < eps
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
    h, v = ((p, q), (tp, tq)) if h1 else ((tp, tq), (p, q))
    hx1, hx2 = sorted((h[0][0], h[1][0]))
    hy = h[0][1]
    vy1, vy2 = sorted((v[0][1], v[1][1]))
    vx = v[0][0]
    return hx1 - eps <= vx <= hx2 + eps and vy1 - eps <= hy <= vy2 + eps


def parallel_close(p, q, tp, tq, gap=12):
    h1, h2 = abs(p[1] - q[1]) < 0.01, abs(tp[1] - tq[1]) < 0.01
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


def edge_side(pt, boxes):
    """Which box edge a connector endpoint sits on: (box index, side) or None."""
    x, y = pt
    for i, b in enumerate(boxes):
        if abs(x - b["x"]) < 0.6 and b["y"] - 0.6 <= y <= b["y"] + b["h"] + 0.6:
            return i, "left"
        if abs(x - (b["x"] + b["w"])) < 0.6 and b["y"] - 0.6 <= y <= b["y"] + b["h"] + 0.6:
            return i, "right"
        if abs(y - b["y"]) < 0.6 and b["x"] - 0.6 <= x <= b["x"] + b["w"] + 0.6:
            return i, "top"
        if abs(y - (b["y"] + b["h"])) < 0.6 and b["x"] - 0.6 <= x <= b["x"] + b["w"] + 0.6:
            return i, "bottom"
    return None


def check_svg(svg, fig_id, errors):
    def err(msg):
        errors.append(f"{fig_id}: {msg}")

    role = svg.get("role")
    if role != "img":
        err("svg is missing role=\"img\"")
    vb = [num(x) for x in (svg.get("viewBox") or "0 0 0 0").split()]
    if len(vb) != 4 or vb[2] <= 0 or vb[3] <= 0:
        err("bad or missing viewBox")
        vb = [0, 0, 1040, 800]
    vw, vh = vb[2], vb[3]
    children = list(svg)
    if not children or local(children[0].tag) != "title":
        err("<title> is not the first child")
    title = next((c for c in children if local(c.tag) == "title"), None)
    desc = next((c for c in children if local(c.tag) == "desc"), None)
    if title is None or not (title.text or "").strip():
        err("missing <title>")
    elif len((title.text or "").strip()) > 60:
        err(f"<title> is {len((title.text or '').strip())} characters; at most 60")
    if desc is None or not (desc.text or "").strip():
        err("missing <desc>")
    if not (svg.get("aria-labelledby") or "").startswith(fig_id):
        err("aria-labelledby does not reference the title id")

    ids = [el.get("id") for el in svg.iter() if el.get("id")]
    for i in ids:
        if not i.startswith(fig_id):
            err(f"id '{i}' is not prefixed with the figure id")
    if len(ids) != len(set(ids)):
        err("duplicate ids inside the figure")

    rects = [el for el in svg.iter() if local(el.tag) == "rect"]
    texts = [el for el in svg.iter() if local(el.tag) == "text"]
    paths = [el for el in svg.iter() if local(el.tag) == "path" and el.get("data-edge")]

    # node boxes: rx=6 rects (grid nodes); rx=4 rects are stack items; rx=10 is a boundary
    boxes = []
    for r in rects:
        if r.get("rx") in ("6", "6.0"):
            boxes.append({"x": num(r.get("x")), "y": num(r.get("y")), "w": num(r.get("width")),
                          "h": num(r.get("height")), "stroke": r.get("stroke", "")})
    is_grid = not any(r.get("rx") in ("4", "4.0") for r in rects)
    if is_grid and boxes and not paths:
        # a stack figure with no items has no rx="4" chips; its layers span the full width at x=24
        if all(abs(b["x"] - 24) < 0.01 and abs(b["w"] - (vw - 48)) < 0.01 for b in boxes):
            is_grid = False

    if is_grid:
        if len(boxes) > MAX_NODES:
            err(f"{len(boxes)} boxes; budget is {MAX_NODES}")
        if len(paths) > MAX_EDGES:
            err(f"{len(paths)} connectors; budget is {MAX_EDGES}")
        accent = sum(1 for b in boxes if b["stroke"].lower() == ACCENT)
        for p in paths:
            if (p.get("stroke") or "").lower() == ACCENT:
                accent += 1
        if accent > MAX_ACCENT:
            err(f"{accent} accent elements; budget is {MAX_ACCENT}")
        for i, b in enumerate(boxes):
            if b["w"] <= 0 or b["h"] <= 0:
                err(f"box {i} has no size")
            for k in ("x", "y", "w", "h"):
                if abs(b[k] / 4.0 - round(b[k] / 4.0)) > 1e-6:
                    err(f"box {i} {k}={b[k]} is off the 4px grid")
            if b["x"] < 0 or b["y"] < 0 or b["x"] + b["w"] > vw or b["y"] + b["h"] > vh:
                err(f"box {i} sits outside the viewBox")
            for j in range(i + 1, len(boxes)):
                o = boxes[j]
                if not (b["x"] + b["w"] <= o["x"] or o["x"] + o["w"] <= b["x"] or
                        b["y"] + b["h"] <= o["y"] or o["y"] + o["h"] <= b["y"]):
                    err(f"boxes {i} and {j} overlap")

        # connectors
        segs = []
        for p in paths:
            pts = parse_path(p.get("d", ""))
            if len(pts) < 2:
                err(f"connector {p.get('data-edge')} has no geometry")
                continue
            for a, b in zip(pts[:-1], pts[1:]):
                if abs(a[0] - b[0]) > 0.01 and abs(a[1] - b[1]) > 0.01:
                    err(f"connector {p.get('data-edge')} has a diagonal segment {a} -> {b}")
                segs.append((p.get("data-edge"), a, b))
        for label, a, b in segs:
            for i, box in enumerate(boxes):
                if seg_hits_rect(a, b, box):
                    err(f"connector {label} passes through box {i}")
                elif runs_along(a, b, box):
                    err(f"connector {label} runs along the edge of box {i}")
            if a[0] < 0 or a[1] < 0 or b[0] > vw or b[1] > vh:
                err(f"connector {label} leaves the viewBox")
        for i in range(len(segs)):
            l1, a1, b1 = segs[i]
            for j in range(i + 1, len(segs)):
                l2, a2, b2 = segs[j]
                if l1 == l2:
                    continue
                if seg_intersects(a1, b1, a2, b2):
                    err(f"connectors {l1} and {l2} cross or overlap")
                elif parallel_close(a1, b1, a2, b2, 12):
                    err(f"connectors {l1} and {l2} run less than 12px apart")

        # attach points on the same box edge
        attach = {}
        for p in paths:
            pts = parse_path(p.get("d", ""))
            if len(pts) < 2:
                continue
            for pt in (pts[0], pts[-1]):
                hit = edge_side(pt, boxes)
                if hit is None:
                    err(f"connector {p.get('data-edge')} endpoint {pt} is not on a box edge")
                else:
                    attach.setdefault(hit, []).append((pt, p.get("data-edge")))
        for (bi, side), pts in attach.items():
            for i in range(len(pts)):
                for j in range(i + 1, len(pts)):
                    d = abs(pts[i][0][0] - pts[j][0][0]) + abs(pts[i][0][1] - pts[j][0][1])
                    if d < 16:
                        err(f"attach points on box {bi} {side} are {d:.0f}px apart (< 16)")

        # labels: paper rect masks followed by a text.label
        masks = [r for r in rects if (r.get("fill") or "").lower() == PAPER]
        label_texts = [t for t in texts if t.get("class") == "label"]
        if len(masks) < len(label_texts):
            err("a connector label has no opaque mask")
        mask_for_label = {}
        pending = None
        for el in svg.iter():
            tag = local(el.tag)
            if tag == "rect" and (el.get("fill") or "").lower() == PAPER:
                pending = el
            elif tag == "text" and el.get("class") == "label":
                if pending is not None:
                    mask_for_label[id(el)] = pending
                    pending = None
        for r in masks:
            m = {"x": num(r.get("x")), "y": num(r.get("y")), "w": num(r.get("width")), "h": num(r.get("height"))}
            for i, b in enumerate(boxes):
                if not (m["x"] + m["w"] <= b["x"] or b["x"] + b["w"] <= m["x"] or
                        m["y"] + m["h"] <= b["y"] or b["y"] + b["h"] <= m["y"]):
                    err(f"label mask at ({m['x']},{m['y']}) lands on box {i}")
            for label, a, b in segs:
                if seg_hits_rect(a, b, {"x": m["x"] + 1, "y": m["y"] + 1, "w": m["w"] - 2, "h": m["h"] - 2}):
                    err(f"label mask at ({m['x']},{m['y']}) sits on connector {label}")
            if m["x"] < 0 or m["y"] < 0 or m["x"] + m["w"] > vw or m["y"] + m["h"] > vh:
                err(f"label mask at ({m['x']},{m['y']}) is outside the viewBox")
        for t in label_texts:
            txt = (t.text or "").strip()
            if len(txt) > 14:
                err(f"connector label '{txt}' is {len(txt)} characters; at most 14")
            own = mask_for_label.get(id(t))
            if own is not None and len(txt) * LAB_CW + 10 > num(own.get("width")) + 0.01:
                err(f"label '{txt}' is wider than its mask")
        if len(masks) != len(label_texts):
            err(f"{len(label_texts)} labels but {len(masks)} masks")

        # text fit inside boxes
        for t in texts:
            cls = t.get("class") or ""
            if cls == "label":
                continue
            txt = "".join(t.itertext()).strip()
            if not txt:
                continue
            tx, ty = num(t.get("x")), num(t.get("y"))
            owner = None
            for i, b in enumerate(boxes):
                if b["x"] <= tx <= b["x"] + b["w"] and b["y"] <= ty <= b["y"] + b["h"]:
                    owner = b
                    break
            if owner is None:
                continue
            cw = {"eyebrow": EYE_CW, "name": NAME_CW, "key": KEY_CW, "sub": SUB_CW, "mode": SUB_CW}.get(cls, SUB_CW)
            if tx - owner["x"] + len(txt) * cw > owner["x"] + owner["w"] - 6:
                err(f"text '{txt[:30]}' overflows its box")
        # accent fill budget check on node rects only (stroke already counted)
    else:
        # stack figure: layers are rx=6 rects in our builder too, but no data-edge paths
        if len(boxes) > 8:
            err(f"{len(boxes)} layers; at most 8")
        for i, b in enumerate(boxes):
            if b["x"] < 0 or b["y"] < 0 or b["x"] + b["w"] > vw or b["y"] + b["h"] > vh:
                err(f"layer {i} sits outside the viewBox")
        for t in texts:
            txt = "".join(t.itertext()).strip()
            if txt and num(t.get("x")) + len(txt) * SUB_CW > vw:
                err(f"text '{txt[:30]}' runs past the right edge")
    return len(boxes), len(paths)


def main():
    if len(sys.argv) != 2:
        print("usage: verify_geometry.py out.html", file=sys.stderr)
        return 2
    try:
        with open(sys.argv[1], encoding="utf-8") as fh:
            html = fh.read()
    except OSError as exc:
        print(f"verify_geometry: cannot read file: {exc}", file=sys.stderr)
        return 2
    svgs = re.findall(r"<svg\b[^>]*\bclass=\"fig\"[^>]*>.*?</svg>", html, flags=re.S)
    if not svgs:
        print("verify_geometry: no figure SVGs found", file=sys.stderr)
        return 1
    errors = []
    total_boxes = total_edges = 0
    for i, raw in enumerate(svgs):
        m = re.search(r'aria-labelledby="([^"]+)"', raw)
        fig_id = m.group(1) if m else f"svg-{i + 1}"
        if fig_id.endswith("-t"):
            fig_id = fig_id[:-2]
        try:
            svg = ET.fromstring(raw)
        except ET.ParseError as exc:
            errors.append(f"{fig_id}: SVG is not well-formed: {exc}")
            continue
        nb, ne = check_svg(svg, fig_id, errors)
        total_boxes += nb
        total_edges += ne
    if errors:
        print(f"verify_geometry: {len(errors)} problem(s) in {len(svgs)} figure(s)")
        for e in errors:
            print(" - " + e)
        return 1
    print(f"verify_geometry: OK - {len(svgs)} figures, {total_boxes} boxes, {total_edges} connectors, all checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
