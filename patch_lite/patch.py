"""Unified-diff parser and patch applier."""
from __future__ import annotations

import os
import re

HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@(?: (.*))?$")


class PatchError(ValueError):
    pass


def _strip_ab(path):
    if path.startswith("a/") or path.startswith("b/"):
        return path[2:]
    return path


def _is_devnull(path):
    return path.strip() == "/dev/null" or path.strip() == "dev/null"


def parse_patch(text):
    if not isinstance(text, str):
        raise PatchError("patch text must be a string")
    lines = text.splitlines()
    files = []
    i = 0
    n = len(lines)
    while i < n:
        # find --- header
        while i < n and not lines[i].startswith("--- "):
            i += 1
        if i >= n:
            break
        old_header = lines[i]
        i += 1
        if i >= n or not lines[i].startswith("+++ "):
            raise PatchError("expected +++ header after ---")
        new_header = lines[i]
        i += 1
        old_path = old_header[4:].split("\t")[0].strip()
        new_path = new_header[4:].split("\t")[0].strip()
        old_path = _strip_ab(old_path)
        new_path = _strip_ab(new_path)
        hunks = []
        while i < n and not lines[i].startswith("--- "):
            if lines[i].startswith("@@"):
                m = HUNK_RE.match(lines[i])
                if not m:
                    raise PatchError(f"bad hunk header: {lines[i]!r}")
                old_start = int(m.group(1))
                old_count = int(m.group(2)) if m.group(2) is not None else 1
                new_start = int(m.group(3))
                new_count = int(m.group(4)) if m.group(4) is not None else 1
                i += 1
                hunk_lines = []
                while i < n and not lines[i].startswith("@@") and not lines[i].startswith("--- "):
                    if lines[i].startswith("\\"):
                        i += 1
                        continue
                    if lines[i] == "" or lines[i][0] in (" ", "+", "-"):
                        hunk_lines.append(lines[i])
                        i += 1
                    else:
                        break
                hunks.append({
                    "old_start": old_start,
                    "old_count": old_count,
                    "new_start": new_start,
                    "new_count": new_count,
                    "lines": hunk_lines,
                })
            else:
                i += 1
        files.append({"old_path": old_path, "new_path": new_path, "hunks": hunks})
    return files


def _safe_path(root, path):
    if _is_devnull(path):
        return None
    # normalise
    path = path.replace("\\", "/")
    if path.startswith("/"):
        raise PatchError(f"absolute path not allowed: {path}")
    parts = []
    for seg in path.split("/"):
        if seg in ("", "."):
            continue
        if seg == "..":
            raise PatchError(f"path traversal not allowed: {path}")
        parts.append(seg)
    if not parts:
        raise PatchError(f"empty path: {path}")
    return os.path.join(root, *parts)


def _apply_hunk(content_lines, hunk, reverse=False):
    # content_lines: list of str (no trailing newline)
    # returns new list of lines after applying, or None on failure
    old_block = []
    new_block = []
    for line in hunk["lines"]:
        if line == "":
            # treat as context empty line
            old_block.append("")
            new_block.append("")
            continue
        tag = line[0]
        body = line[1:]
        if reverse:
            if tag == "+":
                tag = "-"
            elif tag == "-":
                tag = "+"
        if tag == " ":
            old_block.append(body)
            new_block.append(body)
        elif tag == "-":
            old_block.append(body)
        elif tag == "+":
            new_block.append(body)
        else:
            raise PatchError(f"unknown hunk line: {line!r}")

    # find position
    start = hunk["old_start"] - 1
    if reverse:
        start = hunk["new_start"] - 1
    # search window
    search_range = range(max(0, start - 3), min(len(content_lines), start + 4) + 1)
    # ensure we can match old_block
    pos = None
    for candidate in search_range:
        if candidate + len(old_block) > len(content_lines):
            continue
        ok = True
        for k, expected in enumerate(old_block):
            if content_lines[candidate + k] != expected:
                ok = False
                break
        if ok:
            pos = candidate
            break
    if pos is None:
        # try exact start
        if start + len(old_block) <= len(content_lines):
            ok = all(content_lines[start + k] == old_block[k] for k in range(len(old_block)))
            if ok:
                pos = start
    if pos is None:
        return None
    # apply
    new_lines = content_lines[:pos] + new_block + content_lines[pos + len(old_block):]
    return new_lines


def apply_patch(patch, root=".", dry_run=False, reverse=False):
    if not isinstance(patch, list):
        raise PatchError("patch must be a list (from parse_patch)")
    root = os.path.realpath(root)
    applied = []
    failed = []
    created = []
    deleted = []
    for entry in patch:
        old_path = entry["old_path"]
        new_path = entry["new_path"]
        old_full = _safe_path(root, old_path) if not _is_devnull(old_path) else None
        new_full = _safe_path(root, new_path) if not _is_devnull(new_path) else None

        # determine if creation/deletion
        is_create = _is_devnull(old_path)
        is_delete = _is_devnull(new_path)

        if is_create:
            # build new content from added lines
            content = []
            for hunk in entry["hunks"]:
                for line in hunk["lines"]:
                    if line.startswith("+"):
                        content.append(line[1:])
                    elif line.startswith(" "):
                        content.append(line[1:])
            if not dry_run:
                os.makedirs(os.path.dirname(new_full), exist_ok=True)
                with open(new_full, "w", encoding="utf-8", newline="") as fh:
                    fh.write("\n".join(content))
                    if content:
                        fh.write("\n")
            created.append(new_path)
            applied.append(new_path)
            continue

        if is_delete:
            if not dry_run and old_full and os.path.isfile(old_full):
                os.remove(old_full)
            deleted.append(old_path)
            applied.append(old_path)
            continue

        # modify existing file
        if old_full is None or not os.path.isfile(old_full):
            failed.append({"file": old_path, "reason": "file not found"})
            continue
        with open(old_full, "r", encoding="utf-8") as fh:
            text = fh.read()
        trailing_nl = text.endswith("\n")
        content_lines = text.split("\n")
        if trailing_nl:
            content_lines = content_lines[:-1]

        current = content_lines
        ok = True
        for hunk in entry["hunks"]:
            result = _apply_hunk(current, hunk, reverse=reverse)
            if result is None:
                ok = False
                break
            current = result
        if not ok:
            failed.append({"file": old_path, "reason": "hunk did not apply"})
            continue
        if not dry_run:
            os.makedirs(os.path.dirname(new_full), exist_ok=True)
            out_text = "\n".join(current)
            if trailing_nl and current:
                out_text += "\n"
            with open(new_full, "w", encoding="utf-8", newline="") as fh:
                fh.write(out_text)
        applied.append(old_path if old_path == new_path else f"{old_path} -> {new_path}")
    return {"applied": applied, "failed": failed, "created": created, "deleted": deleted}


def reverse_patch(patch):
    # return a new patch with +/- swapped and paths swapped
    out = []
    for entry in patch:
        new_entry = {
            "old_path": entry["new_path"],
            "new_path": entry["old_path"],
            "hunks": [],
        }
        for hunk in entry["hunks"]:
            new_lines = []
            for line in hunk["lines"]:
                if line.startswith("+"):
                    new_lines.append("-" + line[1:])
                elif line.startswith("-"):
                    new_lines.append("+" + line[1:])
                else:
                    new_lines.append(line)
            new_entry["hunks"].append({
                "old_start": hunk["new_start"],
                "old_count": hunk["new_count"],
                "new_start": hunk["old_start"],
                "new_count": hunk["old_count"],
                "lines": new_lines,
            })
        out.append(new_entry)
    return out
