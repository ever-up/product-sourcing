#!/usr/bin/env python3
"""cross-platform packaging for product-sourcing skill.

Produces ``dist/product-sourcing-<version>.zip`` with a single top-level folder
``product-sourcing/`` (forward-slash entries) so the archive unpacks to a normal
directory tree on macOS/Linux and Windows alike. Pure Python standard library
(``zipfile`` + ``pathlib``), no third-party dependencies.

Usage::

    python scripts/package.py
"""
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL_NAME = "product-sourcing"
DOC_FILES = ("SKILL.md", "README.md", "INSTALL.md", "LICENSE", "CHANGELOG.md")
DIRS = ("scripts", "references", "examples")
EXCLUDE_DIR_PARTS = {"__pycache__", ".git", "dist"}


def _read_version():
    fetch = ROOT / "scripts" / "fetch.py"
    text = fetch.read_text(encoding="utf-8")
    m = re.search(r'^VERSION = "([0-9][0-9.]*)"', text, re.M)
    if not m:
        raise SystemExit("无法从 scripts/fetch.py 读取 VERSION")
    v = m.group(1)
    # 一致性断言：SKILL.md 的 metadata.version 必须与 fetch.py VERSION 一致
    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    mm = re.search(r"^\s*version:\s*([0-9][0-9.]*)\s*$", skill, re.M)
    if not mm or mm.group(1) != v:
        raise SystemExit(
            f"版本不一致：fetch.py VERSION={v}，SKILL.md metadata.version="
            f"{mm.group(1) if mm else '<缺失>'}")
    return v


def _iter_payload():
    """Yield (arcname, fs_path) pairs using forward-slash arcnames."""
    for f in DOC_FILES:
        p = ROOT / f
        if p.exists():
            yield f"{SKILL_NAME}/{f}", p
    for d in DIRS:
        base = ROOT / d
        if not base.is_dir():
            continue
        for p in sorted(base.rglob("*")):
            if not p.is_file():
                continue
            rel = p.relative_to(ROOT)
            parts = rel.parts
            if any(part in EXCLUDE_DIR_PARTS for part in parts):
                continue
            # zipfile 需要正斜杠 arcname 才能在任意平台解压为目录树
            yield f"{SKILL_NAME}/{'/'.join(parts)}", p


def main(argv=None):  # noqa: D401
    argv = list(sys.argv[1:] if argv is None else argv)
    version = _read_version()
    dist = ROOT / "dist"
    dist.mkdir(exist_ok=True)
    out = dist / f"{SKILL_NAME}-{version}.zip"
    if out.exists():
        out.unlink()

    written = set()
    count = 0
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for arcname, p in _iter_payload():
            if arcname in written:
                raise SystemExit(f"重复条目名: {arcname}")
            written.add(arcname)
            zf.write(p, arcname)
            count += 1

    # 读回校验：条目必须是 product-sourcing/... 正斜杠，不得出现反斜杠或裸文件名
    bad = []
    with zipfile.ZipFile(out, "r") as zf:
        for n in zf.namelist():
            if "\\" in n or not n.startswith(SKILL_NAME + "/"):
                bad.append(n)
    if bad:
        out.unlink()
        raise SystemExit(f"zip 结构校验失败（含反斜杠或裸文件名）: {bad}")

    print(f"packaged: {out}")
    print(f"top-level folder inside zip: {SKILL_NAME}/")
    print(f"entries: {count}")
    return 0


if __name__ == "__main__":
    sys.exit(main())