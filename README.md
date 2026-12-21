# patch-lite

Zero-dependency **unified-diff parser and patch applier** (Python 3.8+
stdlib only): parse `diff -u` / `git diff` output, apply hunks to files with
context matching, create new files, delete files, handle multiple files in
one patch, reverse patches, and report per-hunk success/failure. Includes a
CLI and a Python API.

## Usage

```bash
python -m patch_lite apply changes.patch
python -m patch_lite apply changes.patch --dry-run
python -m patch_lite apply changes.patch --reverse
python -m patch_lite show changes.patch
```

```python
from patch_lite import parse_patch, apply_patch

patch = parse_patch(diff_text)
result = apply_patch(patch, root=".", dry_run=False)
print(result)  # {'applied': [...], 'failed': [...], 'created': [...]}
```

## Supported diff features

- `--- a/file` / `+++ b/file` headers (with optional timestamps).
- `@@ -l,s +l,s @@` hunk headers (optional section label).
- Context lines (` `), additions (`+`), deletions (`-`).
- New file creation (`--- /dev/null`), file deletion (`+++ /dev/null`).
- Multiple files in one patch.
- `\ No newline at end of file` markers (best-effort).
- Reverse application (`--reverse` swaps + and -).

## Honest scope

- No fuzz factor, no offset shifting beyond exact context matching with a
  small search window (±3 lines) for the hunk start.
- No binary patches, no rename detection, no mode changes.
- Line endings are normalised to `\n` on apply; CRLF files may be altered.
- Path traversal in patch headers is rejected (`..`, absolute paths).

## Tests

```bash
python -m unittest discover -s tests -v
```

Tests cover parsing single/multi-file patches, context/add/del, new-file
creation, deletion, no-newline markers, reverse application, dry-run,
exact context failure, path-traversal rejection, and the CLI.

## License

MIT
