# profile-repo

Skill version 1.1.0.

`profile-repo` is an agent skill that turns a repository into one illustrated, print-ready HTML profile. The page says what the project does, how one unit of work flows, what the stack is, how callers prove identity, what crosses the system edge, which records it keeps, and which framework shapes the design.

## What the page contains

The page is a single self-contained HTML file. Sections are lettered in this order:

| Section | What it shows |
|---|---|
| A. At a glance | What the project does, the main steps, and dated status |
| B. Workflow | One unit of work from entry to result |
| C. Tech stack | Layers from people and UI down to the platform |
| D. Authentication | What proves identity for each caller, or the trust boundary when there is none |
| E. DFD level 0 | Data that crosses the system edge |
| F. ERD level 0 | The records the system reads, writes, or produces |
| G. Framework | The framework or platform the design leans on |

When the repository has evidence, the page also adds Operations, Failure and fallback, and Quality gates.

## Requirements

- Python 3.9 or later. The scripts use the standard library only.
- Optional: Chrome or Chromium, for screenshots from `render_check.py`.
- For agent use, install this folder as a skill named `profile-repo`.
- Figure work also uses the [diagram-design](https://github.com/cathrynlavery/diagram-design) skill. Install the `skills/diagram-design` folder from that repository as a skill named `diagram-design`.

## Install

The skill version lives in `SKILL.md`. A published zip is built only after CI finishes successfully.

### From a published skill zip

1. Open this repository on GitHub and go to **Deployments**.
2. Select the `skill` environment and open the latest successful deployment.
3. Follow the deployment link to the workflow run, or to the tagged Release.
4. Download the `profile-repo-*.zip` file and `SHA256SUMS`.
5. Compare the SHA-256, then unzip the skill into your agent's skills directory.

```bash
shasum -a 256 -c SHA256SUMS
# Linux: sha256sum -c SHA256SUMS
unzip profile-repo-1.1.0.zip -d ~/.grok/skills
```

A `main` build is named `profile-repo-1.1.0-<commit>.zip`. A tagged release is named `profile-repo-1.1.0.zip`. Use the file name from `SHA256SUMS`.

Tagged versions are also on the Releases page, with the same zip and `SHA256SUMS`.

### From a clone

Clone this repository into your agent's skills directory. For Hermes or Grok:

```bash
git clone https://github.com/sw30labs/profile-repo.git ~/.hermes/skills/profile-repo
# or
git clone https://github.com/sw30labs/profile-repo.git ~/.grok/skills/profile-repo
```

Other agents use the same layout: a folder named `profile-repo` that contains `SKILL.md`.

| Agent | Skills directory |
|---|---|
| Grok | `~/.grok/skills/profile-repo` |
| Hermes | `~/.hermes/skills/profile-repo` |
| Cursor | `~/.cursor/skills/profile-repo` |
| Claude | `~/.claude/skills/profile-repo` |

The scripts can also be run by hand from a clone.

## Use with an agent

Ask the agent to profile a repository:

```text
Profile this repository: /path/to/repo
```

The agent scans the repository, reads the code and docs, writes `profile.json`, builds the HTML page, and checks it. Working files go in a folder beside the repository, such as `/path/to/repo-profile/`. `SKILL.md` holds the full workflow.

## Use by hand

Run the work in a folder beside the repository. The scan reports the working tree, so leftover outputs in the repo make it dirty. A full run leaves four files in that folder: `inventory.md`, `notes.md`, `profile.json`, and `profile.html`.

From the clone, with the sibling folder as the working directory:

```bash
mkdir -p /path/to/repo-profile
cd /path/to/repo-profile
python3 /path/to/profile-repo/scripts/scan_repo.py /path/to/repo -o inventory.md
```

`scan_repo.py` writes the starting inventory. Read that file, then follow [references/analysis-checklist.md](references/analysis-checklist.md) and keep a `notes.md` ledger of facts with `file:line` evidence. Write `profile.json` from [references/profile-spec.md](references/profile-spec.md), using [examples/blueshift.profile.json](examples/blueshift.profile.json) as the worked spec. Then build and check the page:

```bash
python3 /path/to/profile-repo/scripts/build_profile.py profile.json profile.html
python3 /path/to/profile-repo/scripts/verify_geometry.py profile.html
python3 /path/to/profile-repo/scripts/render_check.py profile.html --screenshot shot.png
```

`verify_geometry.py` and `render_check.py` must both exit 0. Use `--no-browser` to skip screenshots. If the build lists layout problems, fix the spec and rebuild.

Keep secrets, tokens, internal hosts, and personal contact details off the page.

From the clone, the same commands are:

```bash
python3 scripts/scan_repo.py /path/to/repo -o inventory.md
python3 scripts/build_profile.py profile.json profile.html
python3 scripts/verify_geometry.py profile.html
python3 scripts/render_check.py profile.html --screenshot shot.png
```

## Example

This skill can profile any repository. The worked example is a profile of the public [BLUESHIFT](https://github.com/sw30labs/blueshift) repository, including the optional appendices.

```bash
python3 scripts/build_profile.py examples/blueshift.profile.json /tmp/blueshift.html
```

Open `/tmp/blueshift.html` in a browser to read the full page. The pictures below are sections from that sample BLUESHIFT profile.

![Sample BLUESHIFT profile produced by profile-repo, section A: what the project does, the main steps, and where it stands](docs/blueshift-summary.png)

![Sample BLUESHIFT profile produced by profile-repo, section B: one alert becoming a closed case](docs/blueshift-workflow.png)

The diagrams are inspired by Cathryn Lavery's [diagram-design](https://github.com/cathrynlavery/diagram-design) repository.

## Layout

| Path | Role |
|---|---|
| `SKILL.md` | Agent workflow and skill version |
| `scripts/scan_repo.py` | Read-only repository scan |
| `scripts/build_profile.py` | `profile.json` to HTML |
| `scripts/verify_geometry.py` | Figure geometry and accessibility checks |
| `scripts/render_check.py` | Page structure, hygiene scan, optional screenshots |
| `scripts/package_skill.py` | Versioned skill zip and SHA-256 sums |
| `references/` | Checklist, JSON spec, design system, builder invariants |
| `examples/blueshift.profile.json` | Worked `profile.json` for BLUESHIFT |
| `docs/` | Sample screenshots of a BLUESHIFT profile made with this skill |

## License

MIT. See [LICENSE](LICENSE).

The diagrams are inspired by Cathryn Lavery's [diagram-design](https://github.com/cathrynlavery/diagram-design) repository. The design system is adapted from that MIT-licensed work. See [NOTICE](NOTICE).
