"""Export an anonymized ISSTA 2027 artifact and scan for double-anonymous leaks.

Follows docs/paper/PLAN.md (Sections 2 & 5):
  - Exports without .git, CLAUDE.md/AGENTS.md/GEMINI.md, or home paths.
  - Optionally stages prompts, LLM responses, generators, rule cards, and raw results from FUZZ_WORK.
  - Scans every exported text file for author names, GitHub handles, institution/course names,
    home directory paths, git/AI trailers, and non-anonymized repo URLs.

Examples:
    python3 src/harness/export_artifact.py --export /tmp/issta_artifact --redact
    python3 src/harness/export_artifact.py --check-dir /tmp/issta_artifact
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent.parent

DEFAULT_INCLUDE = [
    "README.md",
    "src",
    "eval",
    "generators",
    "docs/paper/PINNED.md",
]

EXCLUDED_NAMES = {
    ".git",
    "CLAUDE.md",
    "AGENTS.md",
    "GEMINI.md",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".DS_Store",
}

TEXT_EXTS = {
    ".py", ".sh", ".md", ".txt", ".json", ".jsonl", ".csv", ".sql",
    ".tex", ".bib", ".yml", ".yaml", ".toml", ".cfg", ".ini", ".log",
}

# Patterns that must not appear in a double-anonymous artifact or paper draft.
LEAK_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("author_or_handle", re.compile(r"\b(prabhnoor|prabh1512|niket|janhvi|janhvimittal07|nongpoh|bernard|honey0025)\b", re.I)),
    ("institution_or_course", re.compile(r"\b(PASS-IITG|IIT\s*Guwahati|IITG|CS5187)\b", re.I)),
    ("home_path", re.compile(r"(/Users/[A-Za-z0-9._-]+|/home/[A-Za-z0-9._-]+)")),
    ("ai_or_git_trailer", re.compile(r"(Co-Authored-By:|Claude-Session|claude\.ai/code|Generated with )", re.I)),
]


def _should_skip(rel_parts: tuple[str, ...], name: str) -> bool:
    return name in EXCLUDED_NAMES or any(p in EXCLUDED_NAMES for p in rel_parts)


def _is_text_file(path: Path) -> bool:
    if path.suffix.lower() in TEXT_EXTS or path.name in {"Dockerfile", "Makefile"}:
        return True
    try:
        chunk = path.read_bytes()[:2048]
        return b"\x00" not in chunk
    except OSError:
        return False


def redact_text(text: str) -> str:
    """Apply mechanical home-path and handle redactions when --redact is requested."""
    out = re.sub(r"/Users/[A-Za-z0-9._-]+", "<HOME>", text)
    out = re.sub(r"/home/[A-Za-z0-9._-]+", "<HOME>", out)
    out = re.sub(r"https://github\.com/PASS-IITG/[^\s)\"'>]+", "<ANONYMIZED_REPO_URL>", out, flags=re.I)
    return out


def export_tree(
    src_root: Path,
    dest_dir: Path,
    include_paths: list[str] | None = None,
    fuzz_work: Path | None = None,
    redact: bool = False,
) -> list[str]:
    """Copy artifact files from src_root (and optional fuzz_work) into dest_dir."""
    if dest_dir.exists():
        shutil.rmtree(dest_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)

    copied: list[str] = []
    for rel in include_paths or DEFAULT_INCLUDE:
        src = src_root / rel
        if not src.exists():
            continue
        dst = dest_dir / rel
        if src.is_file():
            dst.parent.mkdir(parents=True, exist_ok=True)
            _copy_file(src, dst, redact=redact)
            copied.append(rel)
            continue
        for item in sorted(src.rglob("*")):
            if item.is_dir():
                continue
            rel_item = item.relative_to(src_root)
            if _should_skip(rel_item.parts, item.name):
                continue
            target = dest_dir / rel_item
            target.parent.mkdir(parents=True, exist_ok=True)
            _copy_file(item, target, redact=redact)
            copied.append(str(rel_item))

    if fuzz_work and fuzz_work.exists():
        for sub in ("results", "generators"):
            sdir = fuzz_work / sub
            if not sdir.exists():
                continue
            for item in sorted(sdir.rglob("*")):
                if item.is_dir() or _should_skip(item.relative_to(fuzz_work).parts, item.name):
                    continue
                rel_item = Path("work") / item.relative_to(fuzz_work)
                target = dest_dir / rel_item
                target.parent.mkdir(parents=True, exist_ok=True)
                _copy_file(item, target, redact=redact)
                copied.append(str(rel_item))
    return copied


def _copy_file(src: Path, dst: Path, redact: bool) -> None:
    if redact and _is_text_file(src):
        text = src.read_text(errors="replace")
        dst.write_text(redact_text(text))
    else:
        shutil.copy2(src, dst)


def scan_for_leaks(root: Path, max_hits: int = 200) -> list[dict]:
    """Scan all text files under root for double-anonymous leaks."""
    leaks: list[dict] = []
    for path in sorted(root.rglob("*")):
        if path.is_dir() or _should_skip(path.relative_to(root).parts, path.name):
            continue
        if not _is_text_file(path):
            continue
        try:
            lines = path.read_text(errors="replace").splitlines()
        except OSError:
            continue
        rel = str(path.relative_to(root))
        for lineno, line in enumerate(lines, start=1):
            for kind, pat in LEAK_PATTERNS:
                m = pat.search(line)
                if m:
                    leaks.append({
                        "file": rel,
                        "line": lineno,
                        "kind": kind,
                        "match": m.group(0),
                    })
                    if len(leaks) >= max_hits:
                        return leaks
    return leaks


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--export", type=Path, default=None, help="Destination directory for anonymized artifact export")
    ap.add_argument("--check-dir", type=Path, default=None, help="Scan an existing directory for anonymity leaks")
    ap.add_argument("--fuzz-work", type=Path, default=None, help="Optional FUZZ_WORK directory to include results/generators")
    ap.add_argument("--redact", action="store_true", help="Mechanically redact home paths and repo URLs in exported text files")
    ap.add_argument("--allow-leaks", action="store_true", help="Exit 0 even if leaks are found (for reporting)")
    args = ap.parse_args()

    if not args.export and not args.check_dir:
        ap.error("Specify --export DIR and/or --check-dir DIR")

    summary: dict = {}
    target_dir = args.check_dir
    if args.export:
        copied = export_tree(REPO_ROOT, args.export, fuzz_work=args.fuzz_work, redact=args.redact)
        summary["exported_files"] = len(copied)
        summary["export_dir"] = str(args.export)
        target_dir = args.export

    leaks = scan_for_leaks(target_dir) if target_dir else []
    summary["leak_count"] = len(leaks)
    summary["leaks"] = leaks
    print(json.dumps(summary, indent=2))
    if leaks and not args.allow_leaks:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
