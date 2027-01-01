#!/usr/bin/env python3
"""package_skill.py - build a versioned skill zip and SHA256SUMS.

Usage:

    python package_skill.py [--out dist] [--commit SHA]

Reads the skill version from SKILL.md, writes profile-repo-<version>.zip
(or profile-repo-<version>-<commit>.zip when --commit is set), and writes
SHA256SUMS beside it. The zip root is the profile-repo/ folder, ready to
unzip into an agent's skills directory.

Standard library only. Exit 0 = packaged; 2 = bad input.
"""

import argparse
import hashlib
import os
import re
import stat
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILL_NAME = "profile-repo"
SKIP_DIRS = {".git", ".github", "dist", "out", "__pycache__", ".venv", ".mypy_cache"}
SKIP_FILES = {".DS_Store", ".env", ".gitignore"}
VERSION_RE = re.compile(r"^version:\s*([0-9]+\.[0-9]+\.[0-9]+(?:-[A-Za-z0-9.-]+)?)\s*$", re.M)
FRONTMATTER_RE = re.compile(r"^---\n(.*?)\n---\n", re.S)
ZIP_TIME = (2026, 1, 1, 0, 0, 0)


def skill_version(root):
    path = os.path.join(root, "SKILL.md")
    try:
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
    except OSError as exc:
        raise ValueError(f"cannot read SKILL.md: {exc}") from exc
    match = FRONTMATTER_RE.match(text)
    if not match:
        raise ValueError("SKILL.md is missing YAML frontmatter")
    version = VERSION_RE.search(match.group(1))
    if not version:
        raise ValueError("SKILL.md frontmatter needs version: MAJOR.MINOR.PATCH")
    return version.group(1)


def iter_skill_files(root):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for name in sorted(filenames):
            if name in SKIP_FILES or name.endswith(".pyc"):
                continue
            full = os.path.join(dirpath, name)
            rel = os.path.relpath(full, root)
            yield full, rel.replace(os.sep, "/")


def zip_info(arcname, mode):
    info = zipfile.ZipInfo(arcname, ZIP_TIME)
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = (mode & 0xFFFF) << 16
    return info


def build_zip(root, zip_path):
    with zipfile.ZipFile(zip_path, "w") as zf:
        for full, rel in iter_skill_files(root):
            mode = os.stat(full).st_mode
            file_mode = 0o755 if mode & stat.S_IXUSR else 0o644
            arcname = f"{SKILL_NAME}/{rel}"
            with open(full, "rb") as fh:
                zf.writestr(zip_info(arcname, file_mode), fh.read())


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main():
    ap = argparse.ArgumentParser(description="Build a versioned profile-repo skill zip")
    ap.add_argument("--out", default="dist", help="output directory (default: dist)")
    ap.add_argument("--commit", default=None, help="short commit id to append to the zip name")
    ap.add_argument("--print-version", action="store_true", help="print the SKILL.md version and exit")
    args = ap.parse_args()

    try:
        version = skill_version(ROOT)
    except ValueError as exc:
        print(f"package_skill: {exc}", file=sys.stderr)
        return 2

    if args.print_version:
        print(version)
        return 0

    commit = None
    if args.commit:
        commit = args.commit.strip()
        if not re.fullmatch(r"[0-9a-fA-F]{7,40}", commit):
            print("package_skill: --commit must be a 7-40 character git SHA", file=sys.stderr)
            return 2
        commit = commit[:7].lower()

    os.makedirs(args.out, exist_ok=True)
    zip_name = f"{SKILL_NAME}-{version}.zip" if not commit else f"{SKILL_NAME}-{version}-{commit}.zip"
    zip_path = os.path.join(args.out, zip_name)
    sums_path = os.path.join(args.out, "SHA256SUMS")

    build_zip(ROOT, zip_path)
    digest = sha256_file(zip_path)
    with open(sums_path, "w", encoding="utf-8") as fh:
        fh.write(f"{digest}  {zip_name}\n")

    print(f"version {version}")
    print(f"wrote {zip_path}")
    print(f"wrote {sums_path}")
    print(f"sha256 {digest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
