"""ShredIt core engine.

Secure deletion that leaves nothing to recover:
  * overwrites a file several times with random data (and a final zero pass)
  * renames it to a random name before removing it, so the directory entry
    does not point at the old name any more
  * wipes folders bottom up (files first, then the empty folders)
  * writes an audit log - because shredding cannot be undone by design

Honest limits: on SSDs with wear levelling, copy-on-write filesystems and
cloud storage, overwriting a file does not guarantee that the old blocks are
gone. ShredIt tells you what it did instead of pretending otherwise.
"""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import stat as stat_module
import sys
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable, Iterable, Iterator

APP_NAME = "ShredIt"
VERSION = "1.0.0"
JOURNAL_VERSION = 1
PROJECT_URL = "https://github.com/hassanelsayed91/shredit"

CHUNK_SIZE = 1024 * 1024
DEFAULT_PASSES = 3

DEFAULT_EXCLUDE_DIRS = [
    "node_modules", ".git", "__pycache__", "$RECYCLE.BIN",
    "System Volume Information", ".venv", "venv",
]


# --------------------------------------------------------------------------- #
# paths
# --------------------------------------------------------------------------- #
def data_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA")
    if not base:
        base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(base) / APP_NAME


def journal_dir() -> Path:
    return data_dir() / "audit"


# --------------------------------------------------------------------------- #
# options
# --------------------------------------------------------------------------- #
@dataclass
class ShredOptions:
    passes: int = DEFAULT_PASSES
    recursive: bool = True
    include_hidden: bool = False
    delete_after: bool = True        # False = overwrite the content, keep the file
    rename_after: bool = True        # random name before the final delete
    zero_pass: bool = True           # final pass writes zeros
    exclude_dirs: list[str] = field(default_factory=lambda: list(DEFAULT_EXCLUDE_DIRS))

    def to_dict(self) -> dict:
        return {
            "passes": self.passes, "recursive": self.recursive,
            "include_hidden": self.include_hidden, "delete_after": self.delete_after,
            "rename_after": self.rename_after, "zero_pass": self.zero_pass,
            "exclude_dirs": self.exclude_dirs,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "ShredOptions":
        opts = cls()
        for key, value in (data or {}).items():
            if hasattr(opts, key):
                setattr(opts, key, value)
        return opts


# --------------------------------------------------------------------------- #
# items
# --------------------------------------------------------------------------- #
@dataclass
class ShredItem:
    path: Path
    kind: str                # file | dir
    size: int = 0
    status: str = "planned"  # planned | shredded | overwritten | skipped | error
    passes: int = 0
    sha256_before: str = ""
    error: str = ""

    def to_dict(self) -> dict:
        return {
            "path": str(self.path), "kind": self.kind, "size": self.size,
            "status": self.status, "passes": self.passes,
            "sha256_before": self.sha256_before, "error": self.error,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "ShredItem":
        return cls(
            path=Path(data["path"]), kind=data.get("kind", "file"),
            size=int(data.get("size") or 0), status=data.get("status", "planned"),
            passes=int(data.get("passes") or 0),
            sha256_before=data.get("sha256_before", ""),
            error=data.get("error", ""),
        )


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #
def human_size(num_bytes: float) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(num_bytes) < 1024 or unit == "TB":
            return f"{num_bytes:.0f} {unit}" if unit == "B" else f"{num_bytes:.1f} {unit}"
        num_bytes /= 1024
    return f"{num_bytes:.1f} TB"


def sha256_of(path: Path, chunk: int = CHUNK_SIZE) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            block = handle.read(chunk)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


def _is_hidden(path: Path) -> bool:
    if path.name.startswith("."):
        return True
    if os.name != "nt":
        return False
    try:
        attrs = path.stat().st_file_attributes
    except (OSError, AttributeError):
        return False
    hidden = getattr(stat_module, "FILE_ATTRIBUTE_HIDDEN", 0x2)
    system = getattr(stat_module, "FILE_ATTRIBUTE_SYSTEM", 0x4)
    return bool(attrs & (hidden | system))


def _random_name(length: int = 12) -> str:
    return secrets.token_hex(length)


# --------------------------------------------------------------------------- #
# planning
# --------------------------------------------------------------------------- #
def plan_shred(target: str | os.PathLike, options: ShredOptions | None = None) -> list[ShredItem]:
    """Work out what would be shredded. Touches nothing on disk."""
    options = options or ShredOptions()
    if options.passes < 1:
        raise ValueError("passes must be at least 1")

    path = Path(target).expanduser()
    if not path.exists():
        raise FileNotFoundError(f"no such file or folder: {path}")

    items: list[ShredItem] = []

    if path.is_file():
        items.append(_make_item(path, "file"))
        return items

    # folder: files first, then the folders (deepest first, target included)
    files: list[Path] = []
    folders: list[Path] = [path]
    for dirpath, dirnames, filenames in os.walk(path):
        dirnames[:] = [d for d in dirnames
                       if d.lower() not in {d2.lower() for d2 in options.exclude_dirs}]
        if not options.include_hidden:
            dirnames[:] = [d for d in dirnames if not d.startswith(".")]
        current = Path(dirpath)
        if current != path:
            folders.append(current)
        for name in filenames:
            child = current / name
            if child.is_symlink():
                continue
            if not options.include_hidden and _is_hidden(child):
                continue
            files.append(child)

    for item_path in files:
        items.append(_make_item(item_path, "file"))
    for folder in sorted(folders, key=lambda p: len(p.parts), reverse=True):
        items.append(ShredItem(path=folder, kind="dir", size=0))
    return items


def _make_item(path: Path, kind: str) -> ShredItem:
    try:
        st = path.stat()
        size = st.st_size
    except OSError:
        size = 0
    digest = ""
    if kind == "file":
        try:
            digest = sha256_of(path)
        except OSError:
            digest = ""
    return ShredItem(path=path, kind=kind, size=size, sha256_before=digest)


# --------------------------------------------------------------------------- #
# shredding
# --------------------------------------------------------------------------- #
def shred_file(
    path: Path,
    passes: int = DEFAULT_PASSES,
    zero_pass: bool = True,
    delete_after: bool = True,
    rename_after: bool = True,
    progress: Callable[[int, int], None] | None = None,
) -> tuple[int, str]:
    """Overwrite a file with random data. Returns (bytes written, sha256 after)."""
    size = path.stat().st_size
    total_passes = passes + (1 if zero_pass else 0)
    written = 0

    with path.open("r+b") as handle:
        for index in range(total_passes):
            zeros = zero_pass and index == total_passes - 1
            handle.seek(0)
            remaining = size
            while remaining > 0:
                block_size = min(CHUNK_SIZE, remaining)
                if zeros:
                    block = b"\x00" * block_size
                else:
                    block = os.urandom(block_size)
                handle.write(block)
                remaining -= block_size
                written += block_size
                if progress:
                    progress(written, size * total_passes)
            handle.flush()
            os.fsync(handle.fileno())

    digest = sha256_of(path)

    if delete_after:
        if rename_after:
            temp = path.with_name(_random_name() + path.suffix)
            try:
                os.replace(str(path), str(temp))
                path = temp
            except OSError:
                pass
        try:
            path.unlink()
        except FileNotFoundError:
            pass
    return written, digest


def execute_shred(
    items: list[ShredItem],
    options: ShredOptions | None = None,
    dry_run: bool = False,
    record: bool = True,
    progress: Callable[[ShredItem, int, int], None] | None = None,
):
    """Shred every planned item. Returns (summary, audit_log_path)."""
    options = options or ShredOptions()
    summary: Counter = Counter()

    if dry_run:
        for item in items:
            summary[item.status] += 1
        return summary, None

    for item in items:
        if item.kind == "file":
            try:
                if not item.path.exists():
                    item.status, item.error = "skipped", "file no longer exists"
                    summary["skipped"] += 1
                    continue
                written, digest = shred_file(
                    item.path,
                    passes=options.passes,
                    zero_pass=options.zero_pass,
                    delete_after=options.delete_after,
                    rename_after=options.rename_after,
                    progress=(lambda done, total, it=item: progress(it, done, total))
                    if progress else None,
                )
                item.passes = options.passes + (1 if options.zero_pass else 0)
                item.status = "shredded" if options.delete_after else "overwritten"
                item.sha256_before = item.sha256_before or ""
                summary[item.status] += 1
            except OSError as exc:
                item.status = "error"
                item.error = f"{type(exc).__name__}: {exc}"
                summary["error"] += 1
        else:
            try:
                if item.path.exists():
                    item.path.rmdir()
                item.status = "shredded"
                summary["shredded"] += 1
            except OSError as exc:
                item.status = "error"
                item.error = f"{type(exc).__name__}: {exc}"
                summary["error"] += 1

    audit = None
    if record:
        audit = _write_audit(items, options)
    return summary, audit


def _write_audit(items: list[ShredItem], options: ShredOptions) -> Path:
    journal_dir().mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")[:-3]
    path = journal_dir() / f"audit-{stamp}-{os.getpid()}.json"
    payload = {
        "app": APP_NAME,
        "version": VERSION,
        "journal_version": JOURNAL_VERSION,
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "note": "irreversible - this log exists for auditing only",
        "options": options.to_dict(),
        "items": [item.to_dict() for item in items],
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)
    return path


def list_audits() -> list[Path]:
    folder = journal_dir()
    if not folder.is_dir():
        return []
    return sorted(folder.glob("audit-*.json"), key=lambda p: p.stat().st_mtime, reverse=True)


def latest_audit() -> Path | None:
    audits = list_audits()
    return audits[0] if audits else None


# --------------------------------------------------------------------------- #
# helpers for the CLI/GUI
# --------------------------------------------------------------------------- #
def summarize(items: Iterable[ShredItem]) -> dict:
    counts: Counter = Counter()
    total = 0
    for item in items:
        counts[item.status] += 1
        total += item.size
    return {"counts": dict(counts), "total_bytes": total}


def estimate_time(items: Iterable[ShredItem], options: ShredOptions) -> float:
    """Rough seconds needed: every pass writes the whole file."""
    total = sum(item.size for item in items)
    passes = options.passes + (1 if options.zero_pass else 0)
    # SSDs do roughly 100-500 MB/s, hard disks a bit slower
    return (total * passes) / (200 * 1024 * 1024)
