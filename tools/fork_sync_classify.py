#!/usr/bin/env python3
"""Классификация diff синхронизации upstream для форка Argus.

Safe => только корневые markdown-файлы и изображения в screenshots/**.
Любой другой путь (QML, JS, sample.sh, manifest.json, qmldir, tests/**, .github/**,
зависимости, прочее) => review.
Риск-сканер добавляет находки в отчёт, но не меняет safe/review сам по себе.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import PurePosixPath

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg"}

RISK_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("url", re.compile(r"https?://|ssh://", re.I)),
    ("network", re.compile(
        r"\b(?:urllib|requests|socket|http\.client|curl|wget|XMLHttpRequest|WebSocket)\b"
        r"|\bfetch\s*\(", re.I)),
    ("process", re.compile(
        r"\b(?:subprocess|os\.system|os\.exec\w*|child_process|ProcessCommand"
        r"|Quickshell\.exec|execSync|spawnSync)\b|shell\s*=\s*True", re.I)),
    ("dynamic_code", re.compile(
        r"\b(?:eval|exec|compile)\s*\(|\b(?:pickle|marshal)\b|__import__"
        r"|\bnew\s+Function\b", re.I)),
    ("encoding", re.compile(r"\b(?:base64|b64decode|b64encode|atob|btoa)\b", re.I)),
    ("privilege", re.compile(r"\b(?:sudo|chmod|chown|pkexec)\b", re.I)),
    ("input_access", re.compile(r"/dev/input|\buinput\b|\bevdev\b|AT-SPI|\batspi\b", re.I)),
    ("destructive", re.compile(
        r"\brm\s+-[a-z]*r[a-z]*f|\bkill\s+-9\b|\bkillall\b|\bpkill\b", re.I)),
]

SENSITIVE_PREFIXES = (
    ".github/",
    "tests/",
    "tools/",
)
SENSITIVE_NAMES = {
    "manifest.json",
    "qmldir",
    "sample.sh",
}
SENSITIVE_SUFFIXES = {".qml", ".js", ".sh"}


@dataclass(frozen=True)
class Change:
    status: str
    path: str
    old_path: str | None = None


@dataclass
class ClassifyResult:
    verdict: str
    changed_files: list[dict[str, str | None]] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)
    findings: list[dict[str, str]] = field(default_factory=list)


def is_safe_path(path: str) -> bool:
    """Только markdown в корне репозитория и изображения в screenshots/**."""
    if not path or path.startswith("/") or "\\" in path or "\x00" in path:
        return False
    pure = PurePosixPath(path)
    if ".." in pure.parts:
        return False
    text = pure.as_posix()
    if text in {".", ""}:
        return False
    if len(pure.parts) == 1 and pure.name.lower().endswith(".md"):
        return True
    if text.startswith("screenshots/") and len(pure.parts) > 1 \
            and pure.suffix.lower() in IMAGE_SUFFIXES:
        return True
    return False


def is_sensitive_path(path: str) -> bool:
    pure = PurePosixPath(path)
    text = pure.as_posix()
    if text.startswith(SENSITIVE_PREFIXES):
        return True
    if pure.name in SENSITIVE_NAMES:
        return True
    if pure.suffix.lower() in SENSITIVE_SUFFIXES:
        return True
    return False


def classify(changes: Iterable[Change],
             added_lines: Iterable[tuple[str, str]] = ()) -> ClassifyResult:
    changed = list(changes)
    files: list[dict[str, str | None]] = [
        {"status": c.status, "path": c.path, "old_path": c.old_path} for c in changed
    ]
    reasons: list[str] = []
    findings: list[dict[str, str]] = []

    for change in changed:
        paths = [change.path]
        if change.old_path:
            paths.append(change.old_path)
        for path in paths:
            if not is_safe_path(path):
                reasons.append(f"path outside auto-merge allowlist: {path}")
        for path in dict.fromkeys(paths):
            if is_sensitive_path(path):
                findings.append({
                    "kind": "sensitive_path",
                    "path": path,
                    "line": "",
                    "reason": "sensitive path changed",
                })

    for path, line in added_lines:
        text = line.rstrip("\r\n")
        for name, pattern in RISK_PATTERNS:
            if pattern.search(text):
                findings.append({
                    "kind": "risk",
                    "path": path,
                    "line": text[:200],
                    "reason": name,
                })

    verdict = "safe" if not reasons else "review"
    return ClassifyResult(verdict=verdict, changed_files=files,
                          reasons=reasons, findings=findings)


def format_json(result: ClassifyResult) -> str:
    return json.dumps({
        "verdict": result.verdict,
        "changed_files": result.changed_files,
        "reasons": result.reasons,
        "findings": result.findings,
    }, ensure_ascii=False, indent=2)


def format_markdown(result: ClassifyResult) -> str:
    lines = [f"### Классификация синхронизации: `{result.verdict}`", ""]
    if result.reasons:
        lines.append("**Причины review:**")
        lines.append("")
        lines.extend(f"- {reason}" for reason in result.reasons)
        lines.append("")
    else:
        lines.append("Все изменённые пути в allowlist (root markdown / screenshots images).")
        lines.append("")
    if result.findings:
        lines.append("**Находки риск-сканера / чувствительные пути:**")
        lines.append("")
        for f in result.findings:
            detail = f" — `{f['line']}`" if f["line"] else ""
            lines.append(f"- `{f['path']}`: {f['reason']}{detail}")
        lines.append("")
    lines.append(f"**Изменённые файлы ({len(result.changed_files)}):**")
    lines.append("")
    for f in result.changed_files:
        old = f" (было: `{f['old_path']}`)" if f.get("old_path") else ""
        lines.append(f"- `{f['status']}` `{f['path']}`{old}")
    return "\n".join(lines) + "\n"


def _git(*args: str) -> str:
    proc = subprocess.run(["git", *args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    if proc.returncode:
        raise RuntimeError(f"git {' '.join(args)} failed: {proc.stderr.strip()}")
    return proc.stdout


def _parse_name_status_z(data: str) -> list[Change]:
    tokens = data.split("\0")
    if tokens and tokens[-1] == "":
        tokens.pop()
    changes: list[Change] = []
    i = 0
    while i < len(tokens):
        status = tokens[i]
        i += 1
        if not status:
            continue
        if status[0] in "RC" and i + 1 < len(tokens):
            old = tokens[i] if i < len(tokens) else ""
            new = tokens[i + 1] if i + 1 < len(tokens) else ""
            i += 2
            changes.append(Change(status=status, path=new, old_path=old))
        else:
            path = tokens[i] if i < len(tokens) else ""
            i += 1
            changes.append(Change(status=status, path=path))
    return changes


def _added_lines(diff_text: str) -> list[tuple[str, str]]:
    result: list[tuple[str, str]] = []
    current = ""
    in_hunk = False
    for raw in diff_text.splitlines():
        line = raw.rstrip("\r\n")
        if line.startswith("diff --git "):
            current = ""
            in_hunk = False
            continue
        if not in_hunk:
            if line.startswith("+++ "):
                target = line[4:].strip()
                current = target[2:] if target.startswith("b/") else ""
            elif line.startswith("@@"):
                in_hunk = True
            continue
        if line.startswith("@@"):
            continue
        if line.startswith("+"):
            result.append((current, line[1:]))
    return result


def get_changes_and_lines(base: str, head: str) -> tuple[list[Change], list[tuple[str, str]]]:
    name_status = _git("diff", "--name-status", "-z", "-M", f"{base}...{head}")
    diff = _git("diff", "--unified=0", "--no-color", "--no-ext-diff",
                f"{base}...{head}")
    return _parse_name_status_z(name_status), _added_lines(diff)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", required=True, help="base ref (e.g. origin/main)")
    parser.add_argument("--head", default="HEAD", help="head ref (default: HEAD)")
    parser.add_argument("--format", choices=("markdown", "json"), default="markdown")
    args = parser.parse_args(argv)
    try:
        changes, added = get_changes_and_lines(args.base, args.head)
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    result = classify(changes, added)
    if args.format == "json":
        print(format_json(result))
    else:
        print(format_markdown(result), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
