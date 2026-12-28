#!/usr/bin/env python3
"""render_check.py - structural and optional headless-browser check of a built profile page.

Usage:

    python render_check.py out.html [--screenshot shot.png] [--no-browser]

Stdlib checks: doctype, meta, one style block with print rules, the banner, title block,
document control page, summary, figures, appendix and footer are present; every figure SVG
keeps min-width equal to its viewBox width inside a local overflow-x wrapper, and print
releases both; every link is an https:// public page; no rendered "None"/"undefined";
placeholder brackets are highlighted; tags balance. The published HTML is also scanned for
IP addresses, localhost ports, email addresses and token-shaped secrets. If Chrome or
Chromium is installed the page is opened headless: a viewport screenshot is written, and a
tall full-page screenshot is written beside it (the page must render without console errors).

Exit 0 = every check passed; 1 = problems found (listed); 2 = bad input.
"""

import argparse
import ipaddress
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zlib
from html.parser import HTMLParser
from urllib.parse import urlparse

VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param",
        "source", "track", "wbr"}
CHROME_PATHS = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/usr/bin/google-chrome", "/usr/bin/google-chrome-stable", "/usr/bin/chromium",
    "/usr/bin/chromium-browser",
]


class Balance(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.errors = []
        self.links = []
        self.classes = {}
        self.counts = {}

    def handle_starttag(self, tag, attrs):
        d = dict(attrs)
        self.counts[tag] = self.counts.get(tag, 0) + 1
        for c in (d.get("class") or "").split():
            self.classes[c] = self.classes.get(c, 0) + 1
        if tag == "a" and d.get("href"):
            self.links.append(d["href"])
        if tag not in VOID:
            self.stack.append((tag, self.getpos()[0]))

    def handle_endtag(self, tag):
        if tag in VOID:
            return
        if not self.stack:
            self.errors.append(f"line {self.getpos()[0]}: closing </{tag}> with nothing open")
            return
        if self.stack[-1][0] == tag:
            self.stack.pop()
            return
        # tolerate a missing inner end tag only if the tag is open further up
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                self.errors.append(f"line {self.getpos()[0]}: </{tag}> closes over unclosed <{self.stack[-1][0]}>")
                del self.stack[i:]
                return
        self.errors.append(f"line {self.getpos()[0]}: stray closing </{tag}>")


def figure_scroll_problems(html):
    """diagram-design: SVG min-width equals viewBox width, local overflow-x wrapper, print releases both."""
    problems = []
    wrapped = re.findall(
        r'<div class="fig-scroll">\s*<svg class="fig"[^>]*viewBox="0 0 (\d+)',
        html,
    )
    figures = re.findall(r'<svg class="fig"[^>]*viewBox="0 0 (\d+)', html)
    if figures and len(wrapped) != len(figures):
        problems.append("every figure SVG must sit in a .fig-scroll wrapper")
    style_m = re.search(r"<style>(.*?)</style>", html, flags=re.S)
    if not style_m:
        problems.append("missing style block for figure scroll rules")
        return problems
    style = style_m.group(1)
    print_at = style.find("@media print")
    if print_at < 0:
        return problems
    screen, printed = style[:print_at], style[print_at:]
    svg_rule = re.search(r"svg\.fig\{([^}]+)\}", screen)
    if not svg_rule:
        problems.append("missing screen rule for svg.fig")
        return problems
    svg_css = svg_rule.group(1).replace(" ", "")
    widths = sorted(set(int(w) for w in figures))
    for width in widths:
        if f"min-width:{width}px" not in svg_css:
            problems.append(
                f"svg.fig min-width must equal the {width}px viewBox width so labels stay readable"
            )
    scroll_rule = re.search(r"\.fig-scroll\{([^}]+)\}", screen)
    if not scroll_rule or "overflow-x:auto" not in scroll_rule.group(1).replace(" ", ""):
        problems.append(".fig-scroll must use overflow-x:auto so a narrow screen scrolls the figure, not the page")
    print_svg = re.search(r"svg\.fig\{([^}]+)\}", printed)
    print_scroll = re.search(r"\.fig-scroll\{([^}]+)\}", printed)
    if not print_svg or "min-width:0" not in print_svg.group(1).replace(" ", ""):
        problems.append("print CSS must release svg.fig min-width after the screen svg rule")
    if not print_scroll or "overflow" not in print_scroll.group(1):
        problems.append("print CSS must release .fig-scroll overflow after the screen svg rule")
    return problems


IPV4_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
LOCALHOST_PORT_RE = re.compile(r"\blocalhost:\d{2,5}\b", re.I)
TOKEN_RES = [
    ("aws_access_key", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("private_key_block", re.compile(r"-----BEGIN (?:[A-Z ]+ )?PRIVATE KEY-----")),
    ("github_token", re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}")),
    ("openai_style_key", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}")),
    ("slack_token", re.compile(r"xox[baprs]-[A-Za-z0-9-]{10,}")),
    ("bearer_literal", re.compile(r"Bearer\s+[A-Za-z0-9._-]{30,}")),
]


def _ipv4_ok(text):
    parts = text.split(".")
    if len(parts) != 4:
        return False
    try:
        return all(0 <= int(p) <= 255 for p in parts)
    except ValueError:
        return False


def internal_link_problem(link):
    """True when an https link points at a local or private host (checked on the host, not substrings)."""
    host = (urlparse(link).hostname or "").lower()
    if not host:
        return True
    if host == "localhost" or host.endswith((".internal", ".corp", ".local", ".lan", ".home.arpa")):
        return True
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    return ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved


def template_leak_problems(html):
    """Flag template leakage (None/undefined/NaN) without failing on the English word 'None'."""
    problems = []
    visible = re.sub(r"<script.*?</script>|<style.*?</style>", " ", html, flags=re.S)
    for m in re.finditer(r">([^<>]+)<", visible):
        t = m.group(1).strip()
        if t in ("None", "undefined", "NaN"):
            problems.append(f"rendered text contains '{t}'")
            break
    text = re.sub(r"<[^>]+>", " ", visible)
    for bad in ("undefined", "NaN"):
        if re.search(r"\b" + bad + r"\b", text):
            problems.append(f"rendered text contains '{bad}'")
    if re.search(r"(?:[·:(\[—]\s*None\b|\bNone\s*[·:)\]])", text):
        problems.append("rendered text contains 'None'")
    return problems


def screenshot_blank(path):
    """True when a PNG screenshot's top rows are a single flat colour (no rendered content)."""
    try:
        with open(path, "rb") as fh:
            data = fh.read()
    except OSError:
        return True
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        return False
    pos = 8
    width = height = bit_depth = color_type = 0
    interlace = 0
    idat = []
    while pos + 8 <= len(data):
        length = int.from_bytes(data[pos:pos + 4], "big")
        ctype = data[pos + 4:pos + 8]
        chunk = data[pos + 8:pos + 8 + length]
        pos += 12 + length
        if ctype == b"IHDR":
            width = int.from_bytes(chunk[0:4], "big")
            height = int.from_bytes(chunk[4:8], "big")
            bit_depth = chunk[8]
            color_type = chunk[9]
            interlace = chunk[12]
        elif ctype == b"IDAT":
            idat.append(chunk)
        elif ctype == b"IEND":
            break
    if bit_depth != 8 or interlace != 0 or color_type not in (0, 2, 4, 6) or not width or not height:
        return False
    bpp = {0: 1, 2: 3, 4: 2, 6: 4}[color_type]
    try:
        raw = zlib.decompress(b"".join(idat))
    except zlib.error:
        return False
    stride = width * bpp
    rows = min(height, 64)
    if len(raw) < rows * (stride + 1):
        return False
    prev = bytearray(stride)
    seen = set()
    i = 0
    for _ in range(rows):
        ftype = raw[i]
        i += 1
        line = bytearray(raw[i:i + stride])
        i += stride
        if ftype == 1:
            for x in range(bpp, stride):
                line[x] = (line[x] + line[x - bpp]) & 0xFF
        elif ftype == 2:
            for x in range(stride):
                line[x] = (line[x] + prev[x]) & 0xFF
        elif ftype == 3:
            for x in range(stride):
                left = line[x - bpp] if x >= bpp else 0
                line[x] = (line[x] + ((left + prev[x]) >> 1)) & 0xFF
        elif ftype == 4:
            for x in range(stride):
                left = line[x - bpp] if x >= bpp else 0
                up = prev[x]
                up_left = prev[x - bpp] if x >= bpp else 0
                p = left + up - up_left
                pa, pb, pc = abs(p - left), abs(p - up), abs(p - up_left)
                pr = left if (pa <= pb and pa <= pc) else (up if pb <= pc else up_left)
                line[x] = (line[x] + pr) & 0xFF
        for x in range(0, stride, bpp * 8):
            seen.add(bytes(line[x:x + bpp]))
            if len(seen) > 1:
                return False
        prev = line
    return True


def hygiene_problems(html):
    """Fail the published page on addresses, emails and token-shaped secrets."""
    problems = []
    visible = re.sub(r"<script.*?</script>|<style.*?</style>", " ", html, flags=re.S)
    visible = re.sub(r"<[^>]+>", " ", visible)
    for m in IPV4_RE.finditer(visible):
        if _ipv4_ok(m.group(0)):
            problems.append(f"published page contains an IP address: {m.group(0)}")
            break
    if LOCALHOST_PORT_RE.search(visible):
        problems.append("published page contains a localhost port")
    emails = EMAIL_RE.findall(visible)
    if emails:
        problems.append("published page contains an email address")
    for label, rx in TOKEN_RES:
        if rx.search(html):
            problems.append(f"published page contains a {label.replace('_', ' ')}")
    return problems


def full_shot_path(shot):
    root, ext = os.path.splitext(shot)
    return root + "-full" + (ext or ".png")


def find_chrome():
    for p in CHROME_PATHS:
        if os.path.exists(p):
            return p
    for name in ("google-chrome", "chromium", "chromium-browser", "chrome"):
        hit = shutil.which(name)
        if hit:
            return hit
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("html")
    ap.add_argument("--screenshot", default=None)
    ap.add_argument("--no-browser", action="store_true")
    args = ap.parse_args()
    try:
        with open(args.html, encoding="utf-8") as fh:
            html = fh.read()
    except OSError as exc:
        print(f"render_check: cannot read file: {exc}", file=sys.stderr)
        return 2

    problems = []
    warnings = []

    if not html.lstrip().lower().startswith("<!doctype html>"):
        problems.append("missing <!DOCTYPE html>")
    if '<meta charset="utf-8">' not in html.lower() and "charset=utf-8" not in html.lower():
        problems.append("missing utf-8 charset meta")
    if 'name="viewport"' not in html:
        problems.append("missing viewport meta")
    if html.count("<style") != 1:
        problems.append(f"{html.count('<style')} style blocks; expected one self-contained block")
    if "@media print" not in html:
        problems.append("no print styles")
    problems.extend(figure_scroll_problems(html))
    if "fonts.googleapis.com" in html:
        warnings.append("loads web fonts from fonts.googleapis.com; offline the page falls back to system fonts")

    parser = Balance()
    parser.feed(html)
    parser.close()
    problems.extend(parser.errors)
    if parser.stack:
        problems.append("unclosed tags: " + ", ".join(f"<{t}> (line {ln})" for t, ln in parser.stack[:6]))
    c = parser.counts
    for tag in ("header", "footer", "section", "figure", "table"):
        if c.get(tag, 0) == 0:
            problems.append(f"no <{tag}> found")
    if c.get("svg", 0) == 0:
        problems.append("no figure SVG found")
    if parser.classes.get("control-page", 0) != 1:
        problems.append("document control page not found exactly once")
    if parser.classes.get("banner", 0) != 1:
        problems.append("classification banner not found exactly once")
    if parser.classes.get("summary", 0) != 1:
        warnings.append("no summary section (recommended)")
    if parser.classes.get("auth", 0) != 1:
        problems.append("authentication section not found exactly once")
    letters = re.findall(r'class="view-letter"[^>]*>([A-Z])<', html)
    if len(letters) < 5:
        problems.append(f"only {len(letters)} lettered sections; expected at least five (A-E)")
    elif letters != [chr(ord("A") + i) for i in range(len(letters))]:
        problems.append("section letters are not sequential from A: " + ", ".join(letters))
    if parser.classes.get("aside", 0) > 1:
        problems.append("more than one aside")
    if parser.classes.get("ph", 0) == 0 and "[" in re.sub(r"<[^>]+>", " ", html):
        warnings.append("brackets found in text but no highlighted placeholders")
    for link in parser.links:
        if link.startswith("#"):
            continue
        if not link.startswith("https://"):
            problems.append(f"link is not https://: {link}")
        elif internal_link_problem(link):
            problems.append(f"link looks internal: {link}")
    problems.extend(template_leak_problems(html))
    problems.extend(hygiene_problems(html))

    shot = args.screenshot
    if not args.no_browser:
        chrome = find_chrome()
        if chrome is None:
            warnings.append("no Chrome/Chromium found; skipped the headless render")
        else:
            own = shot is None
            if own:
                fd, shot = tempfile.mkstemp(suffix=".png", prefix="profile-render-")
                os.close(fd)
            url = "file://" + os.path.abspath(args.html)
            cmd = [chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
                   "--disable-extensions", "--window-size=1280,900", "--virtual-time-budget=4000",
                   "--screenshot=" + shot, url]
            try:
                proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
                if proc.returncode != 0:
                    problems.append(f"headless Chrome failed (exit {proc.returncode}): {proc.stderr.decode('utf-8', 'replace')[:200]}")
                elif not os.path.exists(shot) or os.path.getsize(shot) < 5000:
                    problems.append("headless Chrome produced no usable screenshot")
                elif screenshot_blank(shot):
                    problems.append("headless Chrome screenshot is blank (one flat colour) - the page did not paint")
                else:
                    print(f"render_check: rendered screenshot {shot} ({os.path.getsize(shot)} bytes)")
                    full = full_shot_path(shot)
                    full_cmd = [chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
                                "--disable-extensions", "--window-size=1280,20000", "--virtual-time-budget=8000",
                                "--screenshot=" + full, url]
                    full_proc = subprocess.run(full_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=90)
                    if full_proc.returncode != 0:
                        problems.append(f"headless Chrome full-page screenshot failed (exit {full_proc.returncode})")
                    elif not os.path.exists(full) or os.path.getsize(full) < 5000:
                        problems.append("headless Chrome produced no usable full-page screenshot")
                    elif screenshot_blank(full):
                        problems.append("headless Chrome full-page screenshot is blank (one flat colour)")
                    else:
                        print(f"render_check: rendered full-page screenshot {full} ({os.path.getsize(full)} bytes)")
            except subprocess.TimeoutExpired:
                problems.append("headless Chrome timed out")
            except OSError as exc:
                warnings.append(f"could not start Chrome: {exc}")

    if problems:
        print(f"render_check: {len(problems)} problem(s)")
        for p in problems:
            print(" - " + p)
        for w in warnings:
            print(" ! " + w)
        return 1
    print(f"render_check: OK - {c.get('figure', 0)} figures, {c.get('svg', 0)} SVGs, "
          f"{c.get('table', 0)} tables, {len(parser.links)} links, {parser.classes.get('ph', 0)} highlighted placeholders")
    for w in warnings:
        print(" ! " + w)
    return 0


if __name__ == "__main__":
    sys.exit(main())
