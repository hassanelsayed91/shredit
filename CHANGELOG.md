# Changelog

## 1.0.0 (2026-11-28)

- Initial release.
- Overwrite files with random data (configurable passes) plus a final zero pass.
- Rename to a random name before the final delete.
- Wipe folders bottom up (files first, then the empty folders).
- `--keep` mode: destroy the content but keep the file.
- Preview before shredding and a clear "cannot be undone" warning.
- Audit log with size, hash before shredding and options used.
- Honest documentation about SSD / cloud limitations.
- Tkinter desktop app and CLI. No runtime dependencies.