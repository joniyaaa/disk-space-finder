"""Find the largest files in a folder."""
import heapq
import os
import queue
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

RESULT_LIMIT = 20


def scan_folder(folder):
    largest = []
    scanned = skipped = total = 0

    def record_error(_error):
        nonlocal skipped
        skipped += 1

    for directory, folders, names in os.walk(folder, onerror=record_error):
        if sys.platform == "win32":
            # Junctions can point outside the selected folder or lead back into it.
            safe_folders = []
            for name in folders:
                try:
                    info = (Path(directory) / name).lstat()
                    if not info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                        safe_folders.append(name)
                except OSError as error:
                    record_error(error)
            folders[:] = safe_folders

        for name in names:
            path = Path(directory) / name
            try:
                info = path.lstat()
            except OSError as error:
                record_error(error)
                continue
            if not stat.S_ISREG(info.st_mode):
                continue
            size = info.st_size
            scanned += 1
            total += size
            entry = (size, str(path))
            if len(largest) < RESULT_LIMIT:
                heapq.heappush(largest, entry)
            else:
                heapq.heappushpop(largest, entry)
    return sorted(largest, reverse=True), scanned, skipped, total


def format_size(size):
    value = float(size)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if value < 1024 or unit == "TiB":
            return f"{size:,} B" if unit == "B" else f"{value:,.1f} {unit}"
        value /= 1024


class DiskSpaceFinder:
    def __init__(self, root):
        self.root = root
        self.results = queue.Queue()
        self.paths = {}
        root.title("Disk Space Finder")
        root.geometry("850x510")
        root.minsize(550, 350)

        self.tabs = ttk.Notebook(root)
        self.tabs.pack(fill="both", expand=True)
        panel = ttk.Frame(self.tabs, padding=18)
        self.scanner_panel = panel
        self.tabs.add(panel, text="File scanner")
        panel.columnconfigure(0, weight=1)
        panel.rowconfigure(3, weight=1)
        ttk.Label(panel, text="Disk Space Finder", font=("TkDefaultFont", 20, "bold")).grid(
            row=0, column=0, sticky="w"
        )
        downloads = Path.home() / "Downloads"
        self.folder = tk.StringVar(value=str(downloads if downloads.is_dir() else Path.home()))
        self.folder_input = ttk.Entry(panel, textvariable=self.folder)
        self.folder_input.grid(row=1, column=0, sticky="ew", pady=12)
        self.browse = ttk.Button(panel, text="Browse…", command=self.choose_folder)
        self.browse.grid(row=1, column=1, padx=6)
        self.scan = ttk.Button(panel, text="Scan folder", command=self.start_scan)
        self.scan.grid(row=1, column=2)
        self.status = tk.StringVar(value="Choose a folder to find its largest files.")
        ttk.Label(panel, textvariable=self.status).grid(row=2, column=0, columnspan=3, sticky="w", pady=(0, 8))

        self.table = ttk.Treeview(panel, columns=("size", "path"), show="headings", selectmode="browse")
        self.table.heading("size", text="Size")
        self.table.heading("path", text="File path")
        self.table.column("size", width=100, minwidth=90, anchor="e", stretch=False)
        self.table.column("path", width=700, minwidth=320)
        self.table.grid(row=3, column=0, columnspan=3, sticky="nsew")
        vertical = ttk.Scrollbar(panel, orient="vertical", command=self.table.yview)
        horizontal = ttk.Scrollbar(panel, orient="horizontal", command=self.table.xview)
        self.table.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        vertical.grid(row=3, column=3, sticky="ns")
        horizontal.grid(row=4, column=0, columnspan=3, sticky="ew")

        actions = ttk.Frame(panel)
        actions.grid(row=5, column=0, columnspan=3, sticky="w", pady=(12, 0))
        self.copy = ttk.Button(actions, text="Copy path", command=self.copy_path, state="disabled")
        self.copy.pack(side="left", padx=(0, 6))
        self.open = ttk.Button(actions, text="Open containing folder", command=self.open_folder, state="disabled")
        self.open.pack(side="left")
        self.table.bind("<<TreeviewSelect>>", self.update_actions)

        optimize = ttk.Frame(self.tabs, padding=18)
        self.tabs.add(optimize, text="Optimize")
        ttk.Label(optimize, text="Drive storage", font=("TkDefaultFont", 20, "bold")).pack(anchor="w")
        self.disk_status = tk.StringVar()
        ttk.Label(optimize, textvariable=self.disk_status).pack(anchor="w", pady=(8, 4))
        self.disk_meter = ttk.Progressbar(optimize, maximum=100)
        self.disk_meter.pack(fill="x", pady=(0, 8))
        ttk.Button(optimize, text="Refresh storage", command=self.refresh_storage).pack(anchor="w")
        ttk.Separator(optimize).pack(fill="x", pady=16)
        ttk.Label(optimize, text="Find large files to review").pack(anchor="w", pady=(0, 6))
        self.quick_scan_buttons = []
        for label, path in (
            ("Scan Downloads", downloads),
            ("Scan temporary files", Path(tempfile.gettempdir())),
        ):
            button = ttk.Button(optimize, text=label, command=lambda path=path: self.quick_scan(path))
            button.pack(anchor="w", pady=3)
            self.quick_scan_buttons.append(button)
        if sys.platform == "win32":
            ttk.Button(optimize, text="Open Windows Storage settings", command=self.open_storage_settings).pack(
                anchor="w", pady=(12, 0)
            )
        self.tabs.bind("<<NotebookTabChanged>>", self.on_tab_changed)

    def on_tab_changed(self, _event):
        if self.tabs.index("current") == 1:
            self.refresh_storage()

    def refresh_storage(self):
        try:
            folder = self.selected_folder()
            usage = shutil.disk_usage(folder)
        except (OSError, RuntimeError, ValueError):
            self.disk_status.set("Choose an existing folder in File scanner to see drive storage.")
            self.disk_meter["value"] = 0
            return
        percent = 100 * usage.used / usage.total if usage.total else 0
        self.disk_meter["value"] = percent
        self.disk_status.set(
            f"{folder.anchor}   {format_size(usage.free)} free of {format_size(usage.total)} "
            f"· {percent:.0f}% used"
        )

    def quick_scan(self, path):
        self.folder.set(str(path))
        self.tabs.select(self.scanner_panel)
        self.start_scan()

    def open_storage_settings(self):
        try:
            os.startfile("ms-settings:storagesense")
        except OSError as error:
            messagebox.showerror("Couldn't open Storage settings", str(error))

    def choose_folder(self):
        current = Path(self.folder.get()).expanduser()
        folder = filedialog.askdirectory(initialdir=str(current if current.is_dir() else Path.home()))
        if folder:
            self.folder.set(folder)

    def selected_folder(self):
        raw = self.folder.get().strip()
        folder = Path(raw).expanduser().absolute()
        if not raw or not folder.is_dir():
            raise ValueError("Choose an existing folder.")
        return folder

    def start_scan(self):
        try:
            folder = self.selected_folder()
        except (OSError, RuntimeError, ValueError):
            messagebox.showerror("Invalid folder", "Choose an existing folder.")
            return
        for widget in (self.scan, self.browse, self.folder_input, *self.quick_scan_buttons):
            widget.state(["disabled"])
        self.table.delete(*self.table.get_children())
        self.paths.clear()
        self.update_actions()
        self.status.set("Scanning…")
        threading.Thread(target=self.scan_worker, args=(folder,), daemon=True).start()
        self.root.after(80, self.show_results)

    def scan_worker(self, folder):
        try:
            self.results.put(scan_folder(folder))
        except (OSError, ValueError) as error:
            self.results.put(error)

    def show_results(self):
        try:
            result = self.results.get_nowait()
        except queue.Empty:
            self.root.after(80, self.show_results)
            return
        for widget in (self.scan, self.browse, self.folder_input, *self.quick_scan_buttons):
            widget.state(["!disabled"])
        if isinstance(result, Exception):
            self.status.set(f"Scan failed: {result}")
            return
        entries, scanned, skipped, total = result
        for size, path in entries:
            row = self.table.insert("", "end", values=(format_size(size), path))
            self.paths[row] = path
        summary = f"{scanned:,} files scanned · {format_size(total)} total · {len(entries)} shown"
        if skipped:
            summary += f" · {skipped:,} read errors"
        self.status.set(summary)

    def update_actions(self, _event=None):
        state = "!disabled" if self.table.selection() else "disabled"
        self.copy.state([state])
        self.open.state([state])

    def copy_path(self):
        path = self.paths[self.table.selection()[0]]
        self.root.clipboard_clear()
        self.root.clipboard_append(path)

    def open_folder(self):
        folder = str(Path(self.paths[self.table.selection()[0]]).parent)
        try:
            if sys.platform == "win32":
                os.startfile(folder)
            else:
                opener = "open" if sys.platform == "darwin" else "xdg-open"
                subprocess.Popen([opener, folder])
        except OSError as error:
            messagebox.showerror("Couldn't open folder", str(error))


if __name__ == "__main__":
    window = tk.Tk()
    DiskSpaceFinder(window)
    window.mainloop()
