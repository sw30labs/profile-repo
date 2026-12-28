# profile-repo

Turn one repository into a single self-contained HTML profile: what the project does, how one unit of work flows, the stack, authentication, data flows, records, and the framework that shapes the design.

The page is print-ready and lettered A–G. When the repository has evidence, it also covers operations, failure and fallback, and quality gates.

## Requirements

- Python 3.9 or later. The scripts use the standard library only.
- Optional: Chrome or Chromium, for screenshots from `render_check.py`.
- For agent use, install this folder as a skill named `profile-repo`.
- Figure work also uses the [diagram-design](https://github.com/cathrynlavery/diagram-design) skill.

## Install

Copy or clone this repository into your agent's skills directory. For example, for Hermes Agent or Grok:

```bash
git clone https://github.com/sw30labs/profile-repo.git ~/.hermes/skills/profile-repo
# or
git clone https://github.com/sw30labs/profile-repo.git ~/.grok/skills/profile-repo
```

Point the agent at `SKILL.md`. The scripts can also be run by hand.

## Use

Run the work in a folder beside the repository, not inside it — the scan reports the working tree, and outputs left in the repo make it dirty.

```bash
python3 scripts/scan_repo.py /path/to/repo -o inventory.md
python3 scripts/build_profile.py profile.json profile.html
python3 scripts/verify_geometry.py profile.html
python3 scripts/render_check.py profile.html --screenshot shot.png
```

`scan_repo.py` writes the starting inventory. The agent then reads the repository, writes `profile.json`, and builds the page. `verify_geometry.py` and `render_check.py` must both exit 0. Use `--no-browser` to skip screenshots.

The run leaves four files in the sibling folder: `inventory.md`, `notes.md`, `profile.json`, and the final `profile.html` (skill version 1.1.0).

Never publish secrets, tokens, internal hosts, or personal contact details on the page. `SKILL.md` and `references/` hold the full workflow.

## Examples

```bash
python3 scripts/build_profile.py examples/blueshift.profile.json /tmp/blueshift.html
```

`examples/blueshift.profile.json` is a profile of the public [BLUESHIFT](https://github.com/sw30labs/blueshift) repository, including the optional appendices.

## Layout

| Path | Role |
|---|---|
| `SKILL.md` | Agent workflow |
| `scripts/scan_repo.py` | Read-only repository scan |
| `scripts/build_profile.py` | `profile.json` to HTML |
| `scripts/verify_geometry.py` | Figure geometry and accessibility checks |
| `scripts/render_check.py` | Page structure, hygiene scan, optional screenshots |
| `references/` | Checklist, JSON spec, design system, builder invariants |
| `examples/` | Worked `profile.json` files |

## License

MIT. See [LICENSE](LICENSE).

The design system is adapted from the MIT-licensed [diagram-design](https://github.com/cathrynlavery/diagram-design) skill by Cathryn Lavery. See [NOTICE](NOTICE).
