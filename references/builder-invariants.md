# Builder invariants and pitfalls

Rules for changing `scripts/build_profile.py` or `scripts/verify_geometry.py`. Each one is a
failure mode that showed up while getting the builder to pass its own checks — keep them intact.

## Connector routing

- `simplify()` may drop a middle point only when the two segments go the same direction
  (dot product > 0). A naive collinear removal collapses a reversal into a straight line that
  slides along a box edge.
- Check every candidate segment against the endpoint boxes too, using the raw (un-inflated) rect:
  `seg_hits_rect` catches a path that re-enters its own box, and `_runs_along` catches a segment
  lying on a box border line (horizontal at `box.y`/`box.b` overlapping the box x-range, vertical
  at `box.x`/`box.r`). Non-endpoint obstacles are inflated by 4; endpoints must not be.
- Reject candidates with consecutive segments reversing direction; a back-and-forth spike renders
  as a line doubled on itself.
- Routing is greedy in edge order. An earlier edge can occupy the only corridor and make a later
  edge unroutable. When the builder reports an edge that cannot be routed, change the layout
  (move the blocking node out of the corridor — e.g. put a helper under the coordinator instead of
  in the target column) rather than loosening the crossing rule.
- Attach slots sit every 16px along a side, nearest the centre first; each routed edge consumes a
  slot. Several edges between the same pair of boxes are fine: they take different slots and stay
  ≥12px apart.

## Labels

- Search multiple positions along the segment, not only the midpoint: when the midpoint is blocked
  above and below, shifting ±8px along the segment usually finds open canvas.
- Compute the gap before snapping to the 4px grid: horizontal mask tops at `line_y - lh - 4` and
  `line_y + 4`; vertical at `line_x + 4` and `line_x - lw - 4`. Offsetting by `lh/2` and then
  snapping eats the visible gap.
- A label mask must clear boxes inflated by 2, other labels inflated by 4, and every connector
  segment inflated by 2. Label width is `len(text) * 5.44 + 10`.
- `verify_geometry.py` pairs each `text.label` with the mask rect that precedes it in document
  order, so a label wider than its own mask fails even when another mask on the figure is wider.
- A straight connector between adjacent boxes has only the gutter for its label (96px in a
  4-column grid). Keep such labels to about 6 characters or the mask cannot fit.

## Grid and layout

- `TOP_PAD = 24`: row 0 at y=0 clips boundary `inflate(10)` and anything above the top row.
  Figures with a boundary use 36 so the boundary label sits clear of the dashed box.
- Derive text limits from the actual box width: `room = w - 24`, char widths name 7.2, sub 4.7,
  eyebrow 5.4, key 5.3. This reproduces the spec limits for standard widths and widens naturally
  for `colspan`.
- Height at `node_h` 80 with `rowspan` 1 fits eyebrow + name + 2 lines below the name; `rowspan` 2
  allows `int((h - 37) / 11.5)` lines below.
- Annotations are routing obstacles; their line limit is `int((w - 16) / 4.7)`. An annotation
  title is optional — an empty title starts the bullets higher in the cell.
- Boundaries inflate by 10, draw behind connectors and nodes, and must not overlap any non-member
  node.
- Marker ids use the figure id (the `aria-labelledby` value minus the trailing `-t`).
  `verify_geometry.py` must strip `-t` before checking the id prefix.
- Stack figures are recognised in `verify_geometry.py` by their rx="4" item rects (grid nodes are
  rx="6"). Stack items must fit one row: fail when the running x passes `W_ - 32`.
- Each figure SVG keeps `min-width` equal to its viewBox width (`W`) at every screen size, inside
  a `.fig-scroll` wrapper with `overflow-x: auto`. The page content box is at least `W` wide so a
  full-size figure fits on a wide screen. Print CSS comes after the `svg.fig` rule and releases
  both `min-width` and the wrapper overflow. Below 720px, grid tables stack with `data-label` on
  each cell. Do not shrink SVGs to the phone width.
- In `build_grid`, validate budgets, overlaps, node text and accent count first; route edges;
  place labels; raise `SpecError("layout problems")` before rendering boundaries so errors do not
  cascade.

## Sections and required parts

- Section order and letters are computed in `build()`: summary A (if present), workflow B, stack C,
  authentication D, dfd E, erd F, extras, appendices. Framework is the first appendix when present;
  optional Operations, Failure and fallback and Quality gates follow it. `section_name()` strips
  any leading letter from `eyebrow`, so the JSON holds plain names.
- `build()` rejects a spec missing any of the four required figure roles (`workflow`, `stack`,
  `dfd`, `erd`), a duplicate required role, the `authentication` object, `notation: "erd"` on the
  ERD, or a role/type mismatch (stack must be `type: stack`, the others `type: grid`).
- Each top-level section renders inside `<section class="view">` with a `.view-head` (big letter,
  letter + name eyebrow, heading) and a top hairline; print starts each view on a new page.
  Authentication renders paragraphs, table, bullets, optional sections and an optional inner
  figure. Inner figures (auth, appendix) keep their own eyebrow and heading without a letter.
- `render_check.py` expects the letter sequence to run A, B, C… and exactly one `.auth` section.

## Checking the output

- Run `verify_geometry.py` and `render_check.py`; both must exit 0. A headless-Chrome screenshot
  counts only when the file exists, is at least 5 KB and is not blank (the top rows of the PNG
  must show more than one colour). `render_check.py` also writes a tall full-page screenshot
  beside `--screenshot` and fails the published HTML on IP addresses, localhost ports, email
  addresses and token-shaped secrets. It flags `None`, `undefined` and `NaN` only as a whole text
  node or `None` beside a separator, so ordinary prose like "None of the services…" passes.
- Negative checks worth keeping: a 10th node must fail the budget, a 35-character name must fail
  the text limit, an `http://` footer link must fail, a label text widened past its own mask
  must fail `verify_geometry.py`, and a diagonal segment injected into a connector path must
  make `verify_geometry.py` exit 1.
- Vision on 7.5px SVG eyebrows misreads letters (e.g. `1 · CODE` read back as `1 · JOB`). Confirm
  against a grep of the built HTML before changing anything.
- In a browser, `capture_screenshot()` reuses one temp path per session — copy each screenshot
  before taking the next.

## Compatibility

The builder is standard-library Python and must stay Python 3.9 compatible (no `match`, no
`X | None` annotations): the default `/usr/bin/python3` on macOS can be 3.9.
