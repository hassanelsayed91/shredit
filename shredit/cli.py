"""Command line interface for ShredIt."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import core
from .core import ShredOptions

BANNER = "ShredIt {v} - secure delete, nothing left to recover".format(v=core.VERSION)
WARNING = "This cannot be undone. There is no undo for a shred."


def _utf8_console() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
        except Exception:  # noqa: BLE001
            pass


def _build_options(args: argparse.Namespace) -> ShredOptions:
    opts = ShredOptions()
    if getattr(args, "passes", None):
        opts.passes = args.passes
    if getattr(args, "recursive", None) is not None:
        opts.recursive = args.recursive
    if getattr(args, "include_hidden", False):
        opts.include_hidden = True
    if getattr(args, "keep", False):
        opts.delete_after = False
    if getattr(args, "no_rename", False):
        opts.rename_after = False
    if getattr(args, "no_zero", False):
        opts.zero_pass = False
    return opts


def _print_plan(items, options: ShredOptions, limit: int | None = None) -> None:
    stats = core.summarize(items)
    files = [item for item in items if item.kind == "file"]
    folders = [item for item in items if item.kind == "dir"]
    print(f"  files: {len(files)}   folders: {len(folders)}   "
          f"total: {core.human_size(stats['total_bytes'])}")
    passes = options.passes + (1 if options.zero_pass else 0)
    print(f"  passes: {passes}   estimated time: {core.estimate_time(items, options):.0f}s")
    if not options.delete_after:
        print("  mode: overwrite only (files are kept, content is destroyed)")
    print()
    if limit is not None:
        for item in items[:limit]:
            size = core.human_size(item.size) if item.size else ""
            print(f"  [{item.kind}] {item.path}  {size}")
        if len(items) > limit:
            print(f"  ... and {len(items) - limit} more")
        print()


def cmd_plan(args: argparse.Namespace) -> int:
    options = _build_options(args)
    items = core.plan_shred(args.target, options)
    print(f"\n{BANNER}\n  target: {args.target}\n")
    _print_plan(items, options, limit=args.limit)
    print(f"  {WARNING}\n")
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    options = _build_options(args)
    items = core.plan_shred(args.target, options)
    print(f"\n{BANNER}\n  target: {args.target}\n")
    _print_plan(items, options, limit=args.limit)
    if not items:
        return 0
    if args.dry_run:
        print("  dry run: nothing was changed.\n")
        return 0

    if not args.yes:
        if not sys.stdin.isatty():
            print("  refusing to shred without --yes in a non-interactive shell.\n")
            return 2
        print(f"  {WARNING}")
        answer = input(f"  Shred {len(items)} item(s)? [y/N] ").strip().lower()
        if answer not in ("y", "yes"):
            print("  cancelled.\n")
            return 0

    summary, audit = core.execute_shred(items, options)
    print(f"  shredded: {summary.get('shredded', 0)}   "
          f"overwritten: {summary.get('overwritten', 0)}   "
          f"skipped: {summary.get('skipped', 0)}   errors: {summary.get('error', 0)}")
    if audit:
        print(f"  audit log: {audit}")
    print()
    return 0 if summary.get("error", 0) == 0 else 1


def cmd_hash(args: argparse.Namespace) -> int:
    path = Path(args.target).expanduser()
    if not path.is_file():
        print(f"error: not a file: {path}", file=sys.stderr)
        return 1
    print(f"\n{BANNER}\n  file: {path}\n")
    print(f"  size:  {core.human_size(path.stat().st_size)}")
    print(f"  sha256: {core.sha256_of(path)}\n")
    return 0


def cmd_audit(args: argparse.Namespace) -> int:
    audits = core.list_audits()
    if not audits:
        print(f"No audit logs yet in {core.journal_dir()}")
        return 0
    print(f"\n  {len(audits)} audit log(s) in {core.journal_dir()}\n")
    for path in audits[:args.limit]:
        import datetime as _dt
        stamp = _dt.datetime.fromtimestamp(path.stat().st_mtime).strftime("%Y-%m-%d %H:%M")
        print(f"  {stamp}   {path.name}")
    print()
    return 0


def cmd_gui(args: argparse.Namespace) -> int:
    try:
        from .gui import main as gui_main
    except ImportError as exc:
        print(f"Tkinter is not available: {exc}", file=sys.stderr)
        return 1
    gui_main(args.target)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="shredit",
        description="Securely delete a file or folder: overwrite it, rename it, remove it.",
    )
    parser.add_argument("--version", action="version", version=f"ShredIt {core.VERSION}")

    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("-p", "--passes", type=int, default=core.DEFAULT_PASSES,
                        help="how many random overwrite passes (default 3)")
    common.add_argument("-r", "--recursive", action="store_true", default=True,
                        help="include subfolders (default)")
    common.add_argument("--no-recursive", dest="recursive", action="store_false",
                        help="only the top level")
    common.add_argument("--include-hidden", action="store_true", help="include hidden files")
    common.add_argument("--keep", action="store_true",
                        help="overwrite the content but keep the file")
    common.add_argument("--no-rename", action="store_true",
                        help="do not rename the file before deleting it")
    common.add_argument("--no-zero", action="store_true",
                        help="skip the final zero pass")
    common.add_argument("-n", "--limit", type=int, default=25, help="how many items to print")

    sub = parser.add_subparsers(dest="command", required=True)

    plan = sub.add_parser("plan", parents=[common], help="show what would be shredded")
    plan.add_argument("target", help="file or folder")
    plan.set_defaults(func=cmd_plan)

    run = sub.add_parser("run", parents=[common], help="actually shred")
    run.add_argument("target", help="file or folder")
    run.add_argument("-y", "--yes", action="store_true", help="skip the confirmation prompt")
    run.add_argument("--dry-run", action="store_true", help="show the plan, change nothing")
    run.set_defaults(func=cmd_run)

    hash_cmd = sub.add_parser("hash", help="show the SHA-256 of a file")
    hash_cmd.add_argument("target")
    hash_cmd.set_defaults(func=cmd_hash)

    audit = sub.add_parser("audit", help="list audit logs")
    audit.add_argument("-n", "--limit", type=int, default=20)
    audit.set_defaults(func=cmd_audit)

    gui = sub.add_parser("gui", help="open the desktop app")
    gui.add_argument("target", nargs="?", help="file or folder to open with")
    gui.set_defaults(func=cmd_gui)

    return parser


def main(argv: list[str] | None = None) -> int:
    _utf8_console()
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except (FileNotFoundError, NotADirectoryError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
