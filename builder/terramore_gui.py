"""Secret of Terramore Builder: the window.

Three buttons: choose Secret of Evermore, choose Terranigma, build. Each file is checked as soon as it is chosen
(SHA-256 of the package's package.json, a 512-byte copier header is ignored); wrong files get a message in simple
words. The build runs in a second process (the same program with --worker), so the window keeps answering and shows a
bar in percent of the build's real steps (tools/build.py reports them as marker files
"<TERRAMORE_PROGRESS>.<percent>"; the window lists the folder and opens none of them) and the time so far. The result
"Secret of Terramore <version>.sfc" is written next to the program only after its SHA-256 matched package.json; then
"Done! ... is in this folder." and a button that opens the folder. The version (package.json "version", from
src/version.txt) stands in the window title and the file name.

The program makes no network connection. It writes only next to itself (the finished ROM, and builder-log.txt after an
error) and into the temporary folder of Windows.

Frozen (builder/make_exe.py, PyInstaller one-file): the package (evernigma.bps, package.json, tools/, src/, music/; no
ROM data) lies in sys._MEIPASS/pkg. From source: python builder/terramore_gui.py --pkg PACKAGE_DIR [--app-dir DIR].

Test hooks: --test-run SOE TN RESULT_JSON chooses the two files through the same functions as the buttons, presses
"Build" with invoke(), waits for the end and writes the shown texts to RESULT_JSON, then closes the window. --worker
SOE TN OUT RESULT_JSON LOG is the build process itself.
"""
import ctypes
import hashlib
import json
import os
import runpy
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path

FROZEN = getattr(sys, "frozen", False)
LOG_NAME = "builder-log.txt"
PROGRESS_NAME = "progress.json"
# On Windows a rename onto a file fails while any process has that file open, and a rename of a file fails while a
# process has it open without sharing. The two renames that are left (the result file, the finished ROM) are tried
# again for RENAME_TRIES * RENAME_WAIT_S seconds; they are never skipped. RESULT_READ_S: so long the window reads a
# result file again that is not whole yet.
RENAME_TRIES, RENAME_WAIT_S = 40, 0.25
RESULT_READ_S = 5.0


def replace_retry(src, dst, tries=None, wait=None):
    """os.replace(src, dst), tried again for some seconds. It fails while another process has dst open (an emulator with the old ROM:
    PermissionError [WinError 5]) or has src open without sharing (a virus scanner on the file just written: [WinError 32]). Returns
    None, or the last error when it never worked; the caller then says what to do (nothing is skipped silently)."""
    tries = RENAME_TRIES if tries is None else tries
    wait = RENAME_WAIT_S if wait is None else wait
    err = None
    for i in range(tries):
        try:
            os.replace(src, dst)
            return None
        except OSError as e:
            err = e
            print(f"rename {Path(src).name} -> {Path(dst).name}: try {i + 1} of {tries}: {e!r}", flush=True)
            time.sleep(wait)
    return err


def seen_percent(progress_path) -> int:
    """the highest step among the worker's marker files "<progress_path>.<percent>" (0 when there is none); only the folder is
    listed, no file is opened"""
    p = Path(progress_path)
    head = p.name + "."
    try:
        return max([0, *(int(n[len(head):]) for n in os.listdir(p.parent) if n.startswith(head) and n[len(head):].isdigit())])
    except OSError:
        return 0


def write_retry(path, data, tries=None, wait=None):
    """write bytes to path, tried again for some seconds (the same two causes as replace_retry). Returns None or the last error."""
    tries = RENAME_TRIES if tries is None else tries
    wait = RENAME_WAIT_S if wait is None else wait
    err = None
    for i in range(tries):
        try:
            Path(path).write_bytes(data)
            return None
        except OSError as e:
            err = e
            print(f"write {Path(path).name}: try {i + 1} of {tries}: {e!r}", flush=True)
            time.sleep(wait)
    return err


def out_name(info) -> str:
    """the built ROM's file name with the package's version"""
    v = info.get("version_line") or info.get("version")  # an internal build's line is "<version>-dev (XXXX)"
    return f"Secret of Terramore {v}.sfc" if v else "Secret of Terramore.sfc"
HEADER = 512

TEXT = {
    'title': 'Secret of Terramore Builder',
    'intro': 'Pick your two ROM files, then click “Build”.',
    'btn_soe': 'Choose Secret of Evermore',
    'btn_tn': 'Choose Terranigma',
    'btn_build': 'Build',
    'btn_open': 'Open folder',
    'none': 'not chosen yet',
    'ok': 'OK: {}',
    'header': "OK: {} (with copier header, that's fine)",
    'wait': 'Building … {} % ({}). Please wait, this takes a few minutes.',
    'done': 'Done! “{}” is in this folder.',
    'missing': 'This file does not exist: {}',
    'unreadable': "I can't read this file: {}",
    'soe_is_tn': "That's your Terranigma file. Please pick Secret of Evermore here.",
    'tn_is_soe': "That's your Secret of Evermore file. Please pick Terranigma here.",
    'soe_other': "That's Secret of Evermore, but not the USA version (or the file was changed). You need Secret of Evermore (USA).",
    'soe_bad': 'This file is not Secret of Evermore (USA).',
    'tn_other': "That's Terranigma, but not the Japanese version (or the file was changed). You need Terranigma (Japan), also called Tenchi Souzou.",
    'tn_bad': 'This file is not Terranigma (Japan). You need Terranigma (Japan), also called Tenchi Souzou.',
    'in_zip': 'Please unzip the folder first (right-click the ZIP file, “Extract All…”) and start the program from there.',
    'not_writable': "I can't save here: {}\nPlease copy the folder to e.g. your desktop and start the program there.",
    'build_failed': 'Something went wrong while building. Please send me the file “builder-log.txt” from this folder.',
    'result_bad': 'The result is not right. Please send me the file “builder-log.txt” from this folder.',
    'out_locked': 'I could not save “{}”. If this file is open in another program (an emulator, for example), please close it and click “Build” again.',
}


def t(key, *args):
    s = TEXT[key]
    return s.format(*args) if args else s


def package_dir(argv) -> Path:
    if "--pkg" in argv:
        return Path(argv[argv.index("--pkg") + 1]).resolve()
    if FROZEN:
        return Path(sys._MEIPASS) / "pkg"
    return Path(__file__).resolve().parent


def app_dir(argv) -> Path:
    if "--app-dir" in argv:
        return Path(argv[argv.index("--app-dir") + 1]).resolve()
    return Path(sys.executable).resolve().parent if FROZEN else Path.cwd()


def read_rom(path):
    """(data without a copier header, header removed) or raises ValueError(message)"""
    p = Path(path)
    if not p.is_file():
        raise ValueError(t("missing", p))
    try:
        data = p.read_bytes()
    except OSError:
        raise ValueError(t("unreadable", p))
    if len(data) % 0x8000 == HEADER:
        return data[HEADER:], True
    return data, False


def internal_titles(data):
    out = []
    for base in (0xFFC0, 0x7FC0):      # HiROM, LoROM
        if len(data) > base + 21:
            out.append(data[base:base + 21].decode("ascii", "replace").upper())
    return " ".join(out)


def check_rom(path, kind, info):
    """kind 'soe' or 'tn': (data, header removed); raises ValueError(message) for a wrong file"""
    data, header = read_rom(path)
    h = hashlib.sha256(data).hexdigest()
    want, other = (info["soe_sha256"], info["tn_sha256"]) if kind == "soe" else (info["tn_sha256"], info["soe_sha256"])
    if h == want:
        return data, header
    if h == other:
        raise ValueError(t("tn_is_soe" if kind == "tn" else "soe_is_tn"))
    titles = internal_titles(data)
    is_tn = "TERRANIGMA" in titles or "TENCHI" in titles
    is_soe = "EVERMORE" in titles
    if kind == "soe":
        raise ValueError(t("soe_other" if is_soe else ("soe_is_tn" if is_tn else "soe_bad")))
    raise ValueError(t("tn_other" if is_tn else ("tn_is_soe" if is_soe else "tn_bad")))


def in_temp(folder: Path) -> bool:
    """started from inside a ZIP in Explorer: Windows runs a copy in the temp folder"""
    tmp = Path(tempfile.gettempdir()).resolve()
    try:
        folder.resolve().relative_to(tmp)
        return True
    except ValueError:
        return False


PROBE_HEAD = ".terramore_write_test_"


def writable(folder: Path) -> bool:
    """can a file be written in this folder? Only the WRITE decides, and nothing is deleted by name: the test file
    deletes itself when it is closed (tempfile.TemporaryFile; on Windows the system takes it away with the last
    handle), so a virus scanner that has just opened it is not in the way."""
    try:
        with tempfile.TemporaryFile(dir=folder, prefix=PROBE_HEAD) as f:
            f.write(b"x")
    except OSError:
        return False
    try:        # test files an older program left behind
        for old in Path(folder).glob(PROBE_HEAD + "*"):
            try:
                old.unlink()
            except OSError:
                pass
    except OSError:
        pass
    return True


# ---------------------------------------------------------------------------------------------- the build process (--worker)

def worker(pkg: Path, soe_path, tn_path, out_path, result_path, log_path) -> int:
    """the build in this process; writes {"code", "key", "detail"} to result_path. 0 = done, 2 = wrong input, 1 = failed"""
    log = open(log_path, "w", encoding="utf-8")
    sys.stdout = sys.stderr = log          # a windowed program has no console (sys.stdout is None)

    started = time.time()

    def finish(code, key, detail=""):
        text = json.dumps({"code": code, "key": key, "detail": detail, "seconds": round(time.time() - started, 1)}).encode("utf-8")
        part = Path(str(result_path) + ".part")      # written whole, then renamed: the window reads it as soon as it is there
        err = write_retry(part, text) or replace_retry(part, result_path)
        if err is not None:
            # the rename never worked. The result is never left out: it is written straight to its place (the window
            # reads a result that is not whole yet again, RESULT_READ_S)
            print("result: not renamed, written in place:", repr(err), flush=True)
            err = write_retry(result_path, text)
            if err is not None:
                print("result: not written:", repr(err), flush=True)      # the window then goes by the exit code and the ROM
        log.flush()
        return code

    info = json.loads((pkg / "package.json").read_text(encoding="utf-8"))
    print("package", pkg, info)
    try:
        soe, _ = check_rom(soe_path, "soe", info)
        tn, _ = check_rom(tn_path, "tn", info)
    except ValueError as e:
        print("input:", e)
        return finish(2, "input", str(e))
    t0 = time.time()
    try:
        # ignore_cleanup_errors: a file of this folder that another process still has open at the end (a virus
        # scanner) must not turn a finished build into a failed one
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            s, n = Path(tmp) / "soe.sfc", Path(tmp) / "tn.sfc"
            s.write_bytes(soe)
            n.write_bytes(tn)
            tools = pkg / "tools"
            sys.path.insert(0, str(tools))
            os.environ["TERRAMORE_PROGRESS"] = str(Path(result_path).with_name(PROGRESS_NAME))   # build.py's steps in percent
            sys.argv = [str(tools / "build.py"), "--soe", str(s), "--tn", str(n), "--from-bps", str(pkg / "evernigma.bps"),
                        *(["--release"] if info.get("release") else [])]  # release or internal build
            os.chdir(pkg)
            try:
                runpy.run_path(str(tools / "build.py"), run_name="__main__")
            except SystemExit as e:
                if e.code not in (0, None):
                    raise RuntimeError(f"build.py: {e.code}")
    except Exception:
        traceback.print_exc()
        return finish(1, "build_failed", traceback.format_exc()[-1500:])
    print(f"build {time.time() - t0:.1f} s")
    rom = (pkg / "build" / "evernigma.sfc").read_bytes()
    sha = hashlib.sha256(rom).hexdigest()
    print("result", sha, "want", info["rom_sha256"])
    if sha != info["rom_sha256"]:
        return finish(1, "result_bad", sha)
    out = Path(out_path)
    part = out.with_name(out.name + ".part")
    # tried again for some seconds, never skipped; when it never works (the old ROM is open in an emulator), a clear
    # message instead of a crash
    err = write_retry(part, rom) or replace_retry(part, out)
    if err is not None:
        print("output not written:", repr(err), flush=True)
        try:
            part.unlink()
        except OSError:
            pass
        return finish(1, "out_locked", repr(err))
    return finish(0, "done", sha)


# ---------------------------------------------------------------------------------------------- the window

class App:
    def __init__(self, pkg: Path, folder: Path, test=None):
        import tkinter as tk
        from tkinter import ttk
        self.pkg, self.folder, self.test = pkg, folder, test
        self.info = json.loads((pkg / "package.json").read_text(encoding="utf-8"))
        self.files = {"soe": None, "tn": None}
        self.proc = None
        self.last = None
        self.version = self.info.get("version_line") or self.info.get("version", "")
        self.out_name = out_name(self.info)
        self.root = tk.Tk()
        self.root.title(f"{t('title')} – {self.version}" if self.version else t("title"))
        self.root.resizable(False, False)
        f = ttk.Frame(self.root, padding=16)
        f.grid(sticky="nsew")
        ttk.Label(f, text=t("intro"), wraplength=480).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 12))
        self.labels, self.buttons = {}, {}
        for row, kind in ((1, "soe"), (2, "tn")):
            b = ttk.Button(f, text=t("btn_" + kind), width=30, command=lambda k=kind: self.choose(k))
            b.grid(row=row, column=0, sticky="w", pady=4)
            lab = tk.Label(f, text=t("none"), anchor="w", justify="left", wraplength=300, fg="#555555")
            lab.grid(row=row, column=1, sticky="w", padx=(10, 0))
            self.buttons[kind], self.labels[kind] = b, lab
        self.build_btn = ttk.Button(f, text=t("btn_build"), width=30, command=self.build, state="disabled")
        self.build_btn.grid(row=3, column=0, sticky="w", pady=(12, 4))
        self.bar = ttk.Progressbar(f, mode="determinate", length=300, maximum=100)
        self.percent = 0
        self.progress_seen = []
        self.status = tk.Label(f, text="", anchor="w", justify="left", wraplength=480)
        self.status.grid(row=5, column=0, columnspan=2, sticky="w", pady=(8, 0))
        self.open_btn = ttk.Button(f, text=t("btn_open"), width=30, command=self.open_folder)
        if in_temp(self.folder):
            self.say(t("in_zip"), error=True)
        elif not writable(self.folder):
            self.say(t("not_writable", self.folder), error=True)

    def say(self, text, error=False, good=False):
        self.status.config(text=text, fg="#B00020" if error else ("#1B5E20" if good else "#000000"))

    def ready(self):
        return all(self.files.values()) and not in_temp(self.folder) and writable(self.folder)

    def choose(self, kind, path=None):
        if path is None:
            from tkinter import filedialog
            path = filedialog.askopenfilename(title=t("btn_" + kind), filetypes=[("SNES ROM", "*.sfc *.smc *.swc *.fig *.bin"), ("*", "*.*")])
            if not path:
                return
        try:
            _, header = check_rom(path, kind, self.info)
            self.files[kind] = path
            self.labels[kind].config(text=t("header" if header else "ok", Path(path).name), fg="#1B5E20")
        except ValueError as e:
            self.files[kind] = None
            self.labels[kind].config(text=str(e), fg="#B00020")
        self.build_btn.config(state="normal" if self.ready() and self.proc is None else "disabled")
        self.open_btn.grid_remove()
        if self.ready():
            self.say("")

    def build(self):
        if self.proc is not None or not self.ready():
            return
        for b in (*self.buttons.values(), self.build_btn):
            b.config(state="disabled")
        self.open_btn.grid_remove()
        self.tmp = Path(tempfile.mkdtemp(prefix="terramore_"))
        self.result, self.log = self.tmp / "result.json", self.tmp / LOG_NAME
        self.progress = self.tmp / PROGRESS_NAME
        self.result_wait = None
        self.percent = 0
        self.bar["value"] = 0
        args = ["--worker", self.files["soe"], self.files["tn"], str(self.folder / self.out_name), str(self.result), str(self.log)]
        cmd = [sys.executable, *args] if FROZEN else [sys.executable, str(Path(__file__).resolve()), "--pkg", str(self.pkg), *args]
        self.proc = subprocess.Popen(cmd, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.t0 = time.time()
        self.bar.grid(row=4, column=0, columnspan=2, sticky="w", pady=(4, 0))
        self.poll()

    def read_progress(self):
        """the worker's last step in percent (tools/build.py progress(); never backwards). The steps are marker files
        "progress.json.<percent>"; the window lists the folder and opens no file, so it can never be in the worker's
        way"""
        p = max(self.percent, min(seen_percent(self.progress), 100))
        if p != self.percent:
            self.progress_seen.append(p)          # the test hook reports the steps the bar showed
        self.percent = p
        return self.percent

    def poll(self):
        # the end is the worker's result file, not the end of its process
        if not self.result.exists() and self.proc.poll() is None:
            s = int(time.time() - self.t0)
            p = self.read_progress()
            self.bar["value"] = p
            self.say(t("wait", p, f"{s // 60}:{s % 60:02d}"))
            self.root.after(250, self.poll)
            return
        self.read_progress()
        try:
            res = json.loads(self.result.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            # a result that is not there or not whole yet is read again for RESULT_READ_S (the worker writes it in
            # place when its rename never worked); after that the worker's exit code and the ROM decide
            if self.result_wait is None:
                self.result_wait = time.time()
            if self.proc.poll() is None or time.time() - self.result_wait < RESULT_READ_S:
                self.root.after(250, self.poll)
                return
            if self.proc.returncode == 0 and (self.folder / self.out_name).exists():
                res = {"code": 0, "key": "done", "detail": "no result file, exit code 0"}
            else:
                res = {"code": 1, "key": "build_failed", "detail": f"worker exit {self.proc.returncode}"}
        self.bar.grid_remove()
        self.proc = None
        for b in self.buttons.values():
            b.config(state="normal")
        self.build_btn.config(state="normal")
        if res["key"] == "done":
            self.percent = 100
            self.say(t("done", self.out_name), good=True)
            self.open_btn.grid(row=6, column=0, sticky="w", pady=(8, 0))
        elif res["key"] == "input":
            self.say(res["detail"], error=True)
        else:
            try:
                (self.folder / LOG_NAME).write_bytes(self.log.read_bytes())
            except OSError:
                pass
            if res["key"] == "out_locked":
                self.say(t("out_locked", self.out_name), error=True)
            else:
                self.say(t(res["key"] if res["key"] in TEXT else "build_failed"), error=True)
        self.last = res
        if self.test:
            self.root.after(500, self.finish_test)

    def open_folder(self):
        out = self.folder / self.out_name
        if out.exists():
            subprocess.Popen(["explorer", "/select,", str(out)])
        else:
            os.startfile(str(self.folder))

    # test hook: the same functions as the buttons, then the texts on screen to a JSON file
    def start_test(self):
        soe, tn, self.test_out = self.test
        self.choose("soe", soe)
        self.choose("tn", tn)
        self.root.update_idletasks()
        self.test_state = {"labels": {k: v.cget("text") for k, v in self.labels.items()}, "build_enabled": str(self.build_btn.cget("state")),
                           "title": self.root.title(), "pid": os.getpid(), "version": self.version, "out_name": self.out_name,
                           "texts": {k: v for k, v in TEXT.items()}}
        Path(self.test_out + ".start").write_text(json.dumps({"pid": os.getpid(), "title": self.root.title()}), encoding="utf-8")
        if str(self.build_btn.cget("state")) == "normal":
            self.build_btn.invoke()
        else:
            self.last = {"key": "not_started"}
            self.root.after(300, self.finish_test)

    def finish_test(self):
        # winfo_ismapped() is false for every widget while the window is minimised: the button counts when it is
        # placed in the grid; the window's state and the mapping are written as well
        self.test_state.update({"status": self.status.cget("text"), "result": self.last, "progress_seen": self.progress_seen,
                                "percent": self.percent,
                                "open_button": self.open_btn.winfo_manager() == "grid", "open_button_mapped": bool(self.open_btn.winfo_ismapped()),
                                "window_state": self.root.state(), "open_button_text": self.open_btn.cget("text")})
        Path(self.test_out).write_text(json.dumps(self.test_state, ensure_ascii=False, indent=1), encoding="utf-8")
        self.root.after(1500, self.root.destroy)     # the result stays on screen a moment (picture of the window)

    def heartbeat(self):
        """a posted WM_NULL to the own window every 250 ms: Tcl's event loop can miss a due timer when many messages come
        from outside; one posted message wakes it at once"""
        import threading
        try:
            hwnd = int(self.root.wm_frame(), 16)
        except (ValueError, Exception):
            return

        def beat():
            while True:
                time.sleep(0.25)
                if not ctypes.windll.user32.PostMessageW(hwnd, 0, 0, 0):     # the window is gone
                    return
        threading.Thread(target=beat, daemon=True).start()

    def run(self):
        if self.test:
            self.root.after(800, self.start_test)
        self.root.after(100, self.heartbeat)
        self.root.mainloop()


def main(argv):
    pkg = package_dir(argv)
    if "--worker" in argv:
        i = argv.index("--worker")
        return worker(pkg, *argv[i + 1:i + 6])
    test = None
    if "--test-run" in argv:
        i = argv.index("--test-run")
        test = tuple(argv[i + 1:i + 4])
    App(pkg, app_dir(argv), test).run()
    return 0


if __name__ == "__main__":
    if sys.stdout is None:          # windowed program: no console
        sys.stdout = sys.stderr = open(os.devnull, "w")
    sys.exit(main(sys.argv[1:]))
