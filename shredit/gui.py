"""Tkinter desktop app for ShredIt."""

from __future__ import annotations

import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from . import core
from .core import ShredItem, ShredOptions


class App:
    def __init__(self, target: str | None = None) -> None:
        self.root = tk.Tk()
        self.root.title("ShredIt")
        self.root.geometry("900x620")
        self.root.minsize(720, 480)

        self.target_var = tk.StringVar(value=target or "")
        self.passes_var = tk.IntVar(value=core.DEFAULT_PASSES)
        self.keep_var = tk.BooleanVar(value=False)
        self.hidden_var = tk.BooleanVar(value=False)
        self.recursive_var = tk.BooleanVar(value=True)

        self.items: list[ShredItem] = []
        self._build()
        self._refresh()

    # ------------------------------------------------------------------ ui
    def _build(self) -> None:
        nb = ttk.Notebook(self.root)
        nb.pack(fill="both", expand=True, padx=8, pady=8)

        shred = ttk.Frame(nb, padding=8)
        nb.add(shred, text="Shred")

        ttk.Label(shred, text="File or folder:").grid(row=0, column=0, sticky="w")
        ttk.Entry(shred, textvariable=self.target_var, width=52).grid(row=0, column=1, sticky="we", padx=4)
        ttk.Button(shred, text="File…", command=self._browse_file).grid(row=0, column=2, padx=4)
        ttk.Button(shred, text="Folder…", command=self._browse_folder).grid(row=0, column=3, padx=4)

        ttk.Label(shred, text="Passes:").grid(row=1, column=0, sticky="w", pady=6)
        ttk.Spinbox(shred, from_=1, to=35, textvariable=self.passes_var, width=6).grid(row=1, column=1, sticky="w", padx=4)
        ttk.Checkbutton(shred, text="Keep the file (overwrite only)", variable=self.keep_var).grid(row=1, column=2, columnspan=2, sticky="w", padx=8)
        ttk.Checkbutton(shred, text="Recursive", variable=self.recursive_var).grid(row=2, column=0, sticky="w")
        ttk.Checkbutton(shred, text="Include hidden", variable=self.hidden_var).grid(row=2, column=1, sticky="w", padx=4)

        ttk.Button(shred, text="Preview", command=self._refresh).grid(row=3, column=0, pady=6, sticky="w")
        ttk.Button(shred, text="Shred", command=self._shred).grid(row=3, column=1, sticky="w", padx=4)

        self.info_var = tk.StringVar(value="Ready.")
        ttk.Label(shred, textvariable=self.info_var).grid(row=4, column=0, columnspan=4, sticky="w", pady=4)

        frame = ttk.Frame(shred)
        frame.grid(row=5, column=0, columnspan=4, sticky="nsew", pady=6)
        shred.rowconfigure(5, weight=1)
        shred.columnconfigure(1, weight=1)
        self.tree = ttk.Treeview(frame, columns=("kind", "path", "size", "status"), show="headings")
        self.tree.heading("kind", text="Kind")
        self.tree.heading("path", text="Path")
        self.tree.heading("size", text="Size")
        self.tree.heading("status", text="Status")
        self.tree.column("kind", width=70)
        self.tree.column("path", width=500)
        self.tree.column("size", width=100)
        self.tree.column("status", width=110)
        vsb = ttk.Scrollbar(frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")

        self.progress = ttk.Progressbar(shred, mode="determinate")
        self.progress.grid(row=6, column=0, columnspan=4, sticky="ew", pady=6)

        audit_tab = ttk.Frame(nb, padding=8)
        nb.add(audit_tab, text="Audit log")
        ttk.Button(audit_tab, text="Refresh", command=self._refresh_audit).grid(row=0, column=0, sticky="w")
        atree_frame = ttk.Frame(audit_tab)
        atree_frame.grid(row=1, column=0, sticky="nsew", pady=6)
        audit_tab.rowconfigure(1, weight=1)
        audit_tab.columnconfigure(0, weight=1)
        self.audit_tree = ttk.Treeview(atree_frame, columns=("when", "name"), show="headings")
        self.audit_tree.heading("when", text="When")
        self.audit_tree.heading("name", text="Log")
        self.audit_tree.column("when", width=180)
        self.audit_tree.column("name", width=560)
        asb = ttk.Scrollbar(atree_frame, orient="vertical", command=self.audit_tree.yview)
        self.audit_tree.configure(yscrollcommand=asb.set)
        self.audit_tree.pack(side="left", fill="both", expand=True)
        asb.pack(side="right", fill="y")

        bar = ttk.Frame(self.root, padding=(8, 0, 8, 8))
        bar.pack(fill="x")
        ttk.Label(bar, text="Shredding is permanent - there is no undo.").pack(side="left")

    # ------------------------------------------------------------- actions
    def _browse_file(self):
        path = filedialog.askopenfilename()
        if path:
            self.target_var.set(path)
            self._refresh()

    def _browse_folder(self):
        path = filedialog.askdirectory()
        if path:
            self.target_var.set(path)
            self._refresh()

    def _options(self):
        opts = core.ShredOptions()
        try:
            opts.passes = max(1, int(self.passes_var.get()))
        except (TypeError, ValueError):
            opts.passes = core.DEFAULT_PASSES
        opts.recursive = self.recursive_var.get()
        opts.include_hidden = self.hidden_var.get()
        opts.delete_after = not self.keep_var.get()
        return opts

    def _refresh(self):
        target = self.target_var.get().strip()
        if not target:
            return
        try:
            self.items = core.plan_shred(target, self._options())
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("Error", str(exc))
            self.items = []
            return
        self.tree.delete(*self.tree.get_children())
        for item in self.items:
            self.tree.insert("", "end", values=(item.kind, str(item.path),
                                              core.human_size(item.size) if item.size else "",
                                              item.status))
        stats = core.summarize(self.items)
        options = self._options()
        self.info_var.set(
            f"{len(self.items)} item(s)   {core.human_size(stats['total_bytes'])}   "
            f"~{core.estimate_time(self.items, options):.0f}s"
        )

    def _shred(self):
        if not self.items:
            self._refresh()
        if not self.items:
            return
        if not messagebox.askyesno("Confirm - this cannot be undone",
                                    f"Shred {len(self.items)} item(s)?"):
            return
        options = self._options()
        items = list(self.items)

        def worker():
            total = max(1, sum(item.size for item in items) *
                        (options.passes + (1 if options.zero_pass else 0)))
            done = {"bytes": 0}

            def on_progress(item, written, size):
                done["bytes"] += 0
                self.root.after(0, lambda: self.progress.configure(
                    value=min(100, written / max(1, size) * 100)))

            summary, audit = core.execute_shred(items, options, progress=on_progress)
            self.root.after(0, lambda: self._done(summary, audit))

        threading.Thread(target=worker, daemon=True).start()

    def _done(self, summary, audit):
        self.progress.configure(value=0)
        messagebox.showinfo(
            "Done",
            f"shredded: {summary.get('shredded', 0)}\n"
            f"overwritten: {summary.get('overwritten', 0)}\n"
            f"errors: {summary.get('error', 0)}"
            + (f"\n\naudit log:\n{audit}" if audit else "")
        )
        self._refresh()
        self._refresh_audit()

    def _refresh_audit(self):
        self.audit_tree.delete(*self.audit_tree.get_children())
        import datetime as _dt
        for path in core.list_audits()[:50]:
            stamp = _dt.datetime.fromtimestamp(path.stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S")
            self.audit_tree.insert("", "end", values=(stamp, path.name))

    def run(self):
        self._refresh_audit()
        self.root.mainloop()


def main(target: str | None = None) -> None:
    App(target).run()


if __name__ == "__main__":
    main()
