# Design system

The builder applies all of this automatically. It is written down so the content you choose fits it.
Adapted from the MIT-licensed `diagram-design` skill by Cathryn Lavery
(github.com/cathrynlavery/diagram-design). This file keeps the profile skin those figures use.

## Colour

| Role | Value | Use |
|---|---|---|
| paper | `#f6f1ea` | page and mask fill |
| ink | `#231a20` | primary text and strokes |
| muted | `#6e5b63` | default connectors, sub-lines |
| soft | `#8a7680` | eyebrows, secondary strokes |
| accent | `#8c1d40` | one or two focal elements per figure, never a signalling system |
| link | `#2f4b7c` | data crossing the system edge, external calls |
| rule | `rgba(35,26,32,0.12)` | hairlines |

## Box treatments

Never give every box the same treatment.

- **focal**: accent tint and stroke, for the main output or the system itself.
- **step**: white with an ink stroke, for code or agents in the repository.
- **store**: light ink tint with a muted stroke, for data stores.
- **external**: faint tint with a light stroke, for outside systems.
- **person**: muted tint with a soft stroke.
- **optional**: dashed, for not live or optional parts.

## Type

- Title: Source Serif 4 1.75rem (h1 only).
- Box names: Source Sans 3 12px/600. Sub-lines: Source Sans 3 9px.
- Eyebrows and type tags: JetBrains Mono 7.5px, upper case, tracked.
- Connector labels: JetBrains Mono 8px, upper case, at most 14 characters.
- Aside: Source Serif 4 italic 15px.

Mono is for technical content only: field names, versions, tags. People's names are always sans.

## Grid

Box origins, sizes and gaps sit on a 4px grid. Columns are fixed per figure (2, 3 or 4).

## Sections

Each view is its own lettered section (A, B, C…): a large serif letter beside the letter and
section name in the eyebrow, then the heading. A hairline separates sections and each section
starts on a new page when printed. The builder computes the letter and the order; write the
`eyebrow` as the plain section name, never with a letter typed in.

The authentication section uses the same colours and box kinds. A dashed boundary around the
local boxes is a good way to show a trust boundary; credentialed flows use link colour.

## Connector rules (the builder enforces them)

1. Orthogonal only, with rounded elbows; never a diagonal.
2. Labels sit off the line on an opaque mask with a visible gap.
3. No overlapping connectors; parallel runs stay at least 12px apart.
4. Attach points on one edge are spread at least 16px apart.
5. A connector never passes through a box that is not its endpoint.
6. No label mask lands on a box.

## Budget and the remove test

At most 9 boxes, 12 connectors and 2 accent elements per figure. Before building, ask:
- Can a box be removed?
- Can two boxes be merged?
- Can a connector go because the layout already says it?
- Can a label go?

Target density is about 4 out of 10.

## Accessibility

Every SVG has `role="img"`, a `<title>` (first child, 60 characters at most) and a `<desc>` (one
sentence of content), with ids prefixed per figure. The builder writes these from `title` and `desc`.

## Anti-patterns (automatic fail)

- Dark mode or glow.
- Shadows.
- The same box for every node.
- Accent on 3 or more elements.
- A legend inside the drawing area (it belongs in the strip at the bottom).
- Unmasked labels.
- Vertical text.
