# profile.json reference

`scripts/build_profile.py` turns one JSON file into the page. Every text field is plain text: HTML is
escaped. Text in `[square brackets]` is shown as a highlighted placeholder, so a reader sees what still
needs an owner's input. The worked example is `examples/blueshift.profile.json`, with the
optional appendices, the authentication figure and a carried-forward document history.

## Top level

| Key | Required | What it holds |
|---|---|---|
| `meta` | yes | `slug`, `eyebrow`, `title`, `subtitle`, `page_title` |
| `document_control` | yes | the document control page (below) |
| `summary` | recommended | the "At a glance" section (A) |
| `figures` | yes | list of figures: `workflow`, `stack`, `dfd`, `erd` (required) and optional `extra` |
| `authentication` | yes | the authentication section (D) |
| `aside` | no | one editorial sentence after the figures |
| `appendices` | no | list of appendices |
| `footer` | yes | `sources`, `links`, `drawn` |

## Sections and letters

The page is split into separate lettered sections in this fixed order: A summary (if present),
B workflow, C tech stack, D authentication, E DFD level 0, F ERD level 0, any `extra` figures,
then appendices. The builder computes the letters and renders them; write each `eyebrow` as the
plain section name (any leading `A · ` is stripped). The builder refuses a spec that is missing
the `workflow`, `stack`, `dfd` or `erd` figure, the `authentication` section, or `notation: "erd"`
on the ERD.

### meta
- `slug`: short id, letters, digits and dashes, 24 characters at most. It prefixes every SVG id.
- `eyebrow`: `"<Project> — repository profile"`. `title`: `"How <Project> works"`.
- `subtitle`: one sentence naming the views on the page. `page_title`: the browser tab title.

### document_control
Strings unless noted. Starred fields are required (write a `[placeholder]` when unknown).

`document_title`, `document_id`, `version*`, `status*`, `classification*`, `prepared_by*`, `owner`,
`reviewers`, `approver`, `repository*`, `ref`, `commit`, `snapshot_date*`, `generated_on`,
`generated_with`, `next_review`, `distribution`.

- `history*` - list of `{version, date, author, change}`, oldest first.
- `approvals` - optional list of `{role, name, date, decision}`.
- `notes` - optional list of strings or `{lead, text}`.

The classification, version and status also print in the banner at the top of the page. The section
prints on its own page when the page is printed.

### summary
`{eyebrow, heading, paragraphs[], table{columns[], rows[[...]]}, bullets[], sections[{heading, paragraphs[], table, bullets[],
after[]}]}`

### bullets
Each item is a string or `{ "lead": "Bold lead.", "text": "The rest of the sentence." }`.

### authentication
`{eyebrow, heading, paragraphs[], table{columns[], rows[[...]]}, bullets[], sections[], figure}`

- `heading` is required; give at least one of `paragraphs`, `table` or `bullets` saying what is
  used and how.
- `table` is normally `Method | Used by | How it works`: people and sign-in, service and job
  credentials, outbound credentials (vault, environment, managed identity), and anything with no
  authentication.
- `bullets` usually cover what is enforced and what is missing; they use the same string or
  `{lead, text}` form as summary bullets.
- `sections` is optional (`heading, paragraphs[], table, bullets[], after[]`).
- `figure` is optional: any figure spec (grid or stack), rendered inside section D. A
  trust-boundary grid works well: the person at col 0, the local UI at col 1, the service (focal)
  at col 2, outside systems at col 3, a store under the service, a boundary around the local
  boxes and an annotation in the empty cell.
- Never write secret values, client IDs, tenant IDs, vault paths or internal hosts here; name the
  mechanism, the trust boundary and the code path. If there is no authentication, say so plainly.

## Figures: common keys

| Key | What it holds |
|---|---|
| `type` | `"grid"` (boxes and connectors) or `"stack"` (layer stack) |
| `role` | `workflow`, `stack`, `dfd`, `erd` (each required once) or `extra` |
| `id` | short and unique on the page |
| `eyebrow` | the plain section name, e.g. `"Workflow"` (the builder adds `B ·`) |
| `heading` | the figure's plain-English headline |
| `title` | SVG title, 60 characters at most |
| `desc` | one sentence describing what the figure shows, in content terms |
| `caption` | list of paragraphs: how to read it, status, what is left out |
| `legend` | optional label overrides (below) |

## Grid figures

- `columns`: 2, 3 or 4. Column width and gutter: 2 → 320/320, 3 → 208/168, 4 → 168/96. Optional
  `col_w`, `gutter`, `node_h` (default 80) and `row_gap` (default 64), all multiples of 4.
- `notation`: `"erd"` draws crow's-foot cardinality instead of arrowheads.
- `nodes`: [{id, row, col, rowspan, colspan, kind, eyebrow, name, key, sub[], modes[], valign}]
  - `kind`: `external` (outside system), `person`, `step` (white box), `focal` (accent; the main
    output), `store` (data store), `optional` (dashed; not live or optional).
  - `eyebrow` is upper case: a number, the actor and the type, e.g. `"2 · AI AGENT"`.
  - `key` is one mono line of field names (ERD keys), `modes` are extra mono lines (e.g. run modes).
  - Text per line, 3 columns: name ≤ 25 characters, sub-line ≤ 39, eyebrow ≤ 34, key ≤ 34.
    4 columns: name ≤ 20, sub-line ≤ 30, eyebrow ≤ 26, key ≤ 27. A colspan widens the box.
  - Height at `node_h` 80: eyebrow + name + 2 sub-lines, or eyebrow + name + key + 1 sub-line.
    More text needs `rowspan` 2. Tall boxes centre their text unless `valign` is `"top"`.
  - `edges`: [[from, to, label, color, style, arrow, card_from, card_to]]
  - `label`: upper case, 14 characters at most. Between neighbouring columns of a 4-column grid,
    13 at most. A label names the data or the relationship, not the code.
  - `color`: `"muted"` (internal, default), `"link"` (data crossing the system edge), `"soft"` (outside the
    system), `"accent"` (counts toward the accent budget).
  - `style`: `"solid"` (default) or `"dashed"` (not live yet, optional, or outside the system - say which
    in the legend).
  - `arrow`: `"end"` (default), `"start"`, `"both"` or `"none"`.
  - ERD only: `card_from` / `card_to`: `"one"`, `"zero_one"`, `"many"`, `"one_many"`, `"zero_many"`.
  - `boundaries`: [[id, label, members[]]] draws a dashed group around member nodes, plus any
    annotation with `boundary` set to the same id. Non-members must not sit inside it.
  - `annotations`: [[row, col, colspan, boundary, title, lines[]]]: a small text block in an empty cell.
    Connectors route around it. Lines are bullets, about 28 characters each in a 4-column grid.
  - `legend`: {"kinds": {kind: label}, "edges": {"link": label, "link-dashed": label, ...}, "boundary": label}.
    The legend lists only the treatments the figure uses.

**Routing.** Every connector is routed automatically: straight if the two boxes share a row or column
with nothing between them, otherwise one rounded elbow, otherwise two. Connectors never cross a box,
never run on top of each other, and keep 16 px between attach points. Labels sit on open canvas. If
the builder cannot route or label something it stops and names it. Fix it by moving the two boxes into
the same row or column, freeing the cells between them, or shortening the label.

**Budgets per figure:** at most 9 nodes, 12 connectors and 2 accent elements (focal nodes plus accent
connectors). Over budget means two figures, an overview and a detail, never a denser one.

## Stack figures

`layers`: `[{kind, name, desc, items: [{name, version, role}]}]`: at most 8 layers and 4 items per
layer. Layer name ≤ 22 characters, desc ≤ 39; item name plus version ≤ about 22; role ≤ 34.
Versions come only from manifests (pinned or constrained), never from memory. The figure with
`"role": "stack"` must use `"type": "stack"`.

## Appendices

`[{eyebrow, heading, intro[]}, figure, sections[{heading, paragraphs[], table, bullets[], after[]}]]`.
`figure` is optional and is any figure spec; it renders inside the appendix. Appendices follow the
lettered figures (G, H, …) and their `eyebrow` is the plain name. Write `"Framework"` first.
When checklist section 3 says the evidence is there, add `"Operations"`, `"Failure and fallback"`
and `"Quality gates"` after it, in that order.

## Footer

`{sources, links: [{text, url}], drawn}`. Links must be `https://` public pages, such as a framework's
official documentation. Never link internal hosts.

## Layout patterns that work (copy them)

1. **Workflow, 4 columns.** The main outside system is a tall box at col 0 spanning the rows it talks
   to. The numbered steps run across row 1. A shared store spans two steps underneath (`colspan` 2).
   The next step sits below the last one. The person who acts on the result sits under the tall box.
   See figure `flow` in the example.
2. **DFD level 0, 3 columns.** Process 0 is at col 1, rows 1-2 (`rowspan` 2). Outside entities sit at
   col 0 and col 2 in rows 1-2, one more above at row 0 col 1, and up to two below at row 3 cols 0
   and 2 (each gets one elbow).
3. **ERD level 0, 3 columns by up to 4 rows.** Place related records in the same row or column so
   every relationship is a straight line.
4. **Hub and helpers (appendix illustration).** The input is at col 0 and the coordinator at col 1.
   The helpers are stacked in col 2 and the outputs sit along the bottom row. A boundary goes around
   the part the framework runs, with an annotation in the empty cell above the coordinator.
5. **Authentication trust boundary (4 columns).** The person is at col 0 row 0, the local UI at
   col 1, the service (focal) at col 2, the first outside system at col 3 row 0. A secret store
   sits under the service at col 2 row 1 and the second outside system at col 3 row 1. A boundary
   goes around the UI, service and store; the annotation goes in the empty cell at row 1 col 1.
   Credentialed flows use link colour; local calls use muted.

**Plan the grid before writing JSON.** Write down each node's row and column, then list every edge
and confirm it is straight (same row or column, nothing between) or has an empty corridor. A
2-elbow path in the row gap collides with any other edge using that gap, so prefer layouts where
every edge is straight. Put an optional or outside node directly under the step that calls it so
that edge is a straight vertical. When two flows run between the same pair (request and response),
draw one `arrow: "both"` edge with a combined label (`JOB / WAV`) rather than two parallel edges
16 px apart, which leave no room for two labels in a 64 px row gap. A straight label between
adjacent columns fits about 6 characters in a 4-column grid (96 px gutter) and about 13 in a
3-column grid (168 px gutter).
