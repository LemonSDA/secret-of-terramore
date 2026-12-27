"""Build "Secret of Terramore Builder.exe" and the ZIP file from the sources of this repository.

    python builder/make_exe.py [OUT_DIR]          the program, the ZIP and SHA256SUMS.txt (default OUT_DIR: build)
    python builder/make_exe.py --package DIR      only the package (rules, patch, package.json), for running it without the .exe

One file made by PyInstaller (one-file, windowed) from builder/terramore_gui.py. Inside, under pkg/, lies the package: the patch, the
rules as readable Python source and package.json. No data of either game is in it, and none is needed to build it.

The rules are loaded from the data files at run time, so PyInstaller cannot see what they import: MODULES names it. EXCLUDES names parts
of Python that the builder never uses (network, TLS, test suites); they stay out of the program.
"""
import hashlib
import importlib.metadata
import json
import os
import re
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
NAME = "Secret of Terramore Builder"
PYTHON = "3.14.0"
# one fixed time for everything that would carry the build time (2026-12-27 00:00 UTC): the same sources give the same program
EPOCH = 1798329600

# the standard-library modules the rules in tools/ import
MODULES = ["argparse", "collections", "concurrent.futures", "concurrent.futures.thread", "configparser", "copy", "hashlib", "json", "math",
           "pathlib", "re", "shutil", "struct", "subprocess", "tempfile", "time", "zlib"]
EXCLUDES = [
    "test", "unittest", "doctest", "pydoc", "pydoc_data", "pdb", "bdb", "_testcapi", "_testinternalcapi", "_testlimitedcapi", "_testbuffer",
    "_testmultiphase", "_testsinglephase", "_testimportmultiple", "_testclinic", "_testconsole", "_ctypes_test", "_remote_debugging",
    "ssl", "_ssl", "_hashlib", "socket", "_socket", "socketserver", "select", "_select", "selectors", "http", "ftplib", "smtplib", "imaplib",
    "poplib", "xmlrpc", "webbrowser", "wsgiref", "urllib.request", "urllib.error", "urllib.response", "urllib.robotparser", "asyncio",
    "_asyncio", "_overlapped", "multiprocessing", "_multiprocessing", "concurrent.futures.process", "concurrent.futures.interpreter",
    "sqlite3", "_sqlite3", "xml", "pyexpat", "curses", "ensurepip", "venv", "idlelib", "lib2to3", "turtle", "turtledemo", "distutils",
    "setuptools", "pip", "pkg_resources", "bz2", "_bz2", "lzma", "_lzma", "_zstd", "compression", "decimal", "_decimal", "_pydecimal",
    "_wmi", "winreg", "_elementtree", "tkinter.test",
]


def sha256(path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def version() -> str:
    """the version line of the game, e.g. "Alpha 0.8.0" (src/version.txt)"""
    return (REPO / "src" / "version.txt").read_text(encoding="utf-8").strip().splitlines()[0].strip()


def make_package(out: Path) -> Path:
    """the package folder as the builder expects it"""
    if out.exists():
        raise SystemExit(f"{out} exists already, please choose a new folder")
    files = {"evernigma_builder.py": HERE / "evernigma_builder.py"}
    for p in sorted((REPO / "patch").iterdir()):
        files[p.name] = p
    for folder, pattern in (("tools", "*.py"), ("tools", "*.json"), ("src", "*"), ("music", "*.json")):
        for p in sorted((REPO / folder).glob(pattern)):
            files[f"{folder}/{p.name}"] = p
    for rel, p in files.items():
        q = out / rel
        q.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(p, q)
        os.utime(q, (EPOCH, EPOCH))
    info = json.loads((out / "package.json").read_text(encoding="utf-8"))
    if info["version"] != version():
        raise SystemExit("package.json and src/version.txt name different versions")
    print(f"package: {len(files)} files in {out}")
    return out


def version_info(path: Path):
    """the details Windows shows in the file's properties"""
    line = version()
    n = [int(x) for x in re.search(r"(\d+)\.(\d+)\.(\d+)", line).groups()] + [0]
    fields = {"FileDescription": NAME, "FileVersion": ".".join(map(str, n)), "InternalName": NAME, "OriginalFilename": NAME + ".exe",
              "ProductName": "Secret of Terramore", "ProductVersion": line, "LegalCopyright": "Unofficial, non-commercial fan project",
              "Comments": "Source code: https://github.com/LemonSDA/secret-of-terramore"}
    strings = ", ".join(f"StringStruct({k!r}, {v!r})" for k, v in fields.items())
    path.write_text(f"VSVersionInfo(ffi=FixedFileInfo(filevers={tuple(n)}, prodvers={tuple(n)}, mask=0x3F, flags=0, OS=0x40004, fileType=1, "
                    f"subtype=0, date=(0, 0)), kids=[StringFileInfo([StringTable('040904B0', [{strings}])]), "
                    "VarFileInfo([VarStruct('Translation', [1033, 1200])])])", encoding="utf-8")


def readme() -> bytes:
    """README.txt for the ZIP: version filled in, UTF-8 with BOM and Windows line ends for Notepad"""
    text = (HERE / "README.txt").read_text(encoding="utf-8")
    heading = text.splitlines()[0].replace("{VERSION}", version())
    text = text.replace("{UNDERLINE}", "=" * len(heading)).replace("{VERSION}", version())
    return b"\xef\xbb\xbf" + "\r\n".join(text.split("\n")).encode("utf-8")


def main(argv) -> int:
    if argv[:1] == ["--package"]:
        make_package(Path(argv[1]).resolve())
        return 0
    if sys.platform != "win32":
        raise SystemExit("The .exe can only be built on Windows. On other systems use --package, see BUILDING.md.")
    if sys.version.split()[0] != PYTHON:
        print(f"note: this is Python {sys.version.split()[0]}, the published program is built with {PYTHON}")
    out = Path(argv[0] if argv else REPO / "build").resolve()
    out.mkdir(parents=True, exist_ok=True)
    pkg = make_package(out / "pkg")
    version_info(out / "version_info.txt")
    cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onefile", "--windowed", "--noupx", "--name", NAME,
           "--distpath", str(out / "dist"), "--workpath", str(out / "work"), "--specpath", str(out),
           "--version-file", str(out / "version_info.txt"), "--add-data", f"{pkg}{os.pathsep}pkg"]
    for m in MODULES:
        cmd += ["--hidden-import", m]
    for m in EXCLUDES:
        cmd += ["--exclude-module", m]
    # a short PATH: otherwise PyInstaller also packs copies of Windows' own runtime files that other programs on this computer brought along
    windows = Path(os.environ["SystemRoot"])
    path = os.pathsep.join(map(str, (Path(sys.executable).parent, sys.base_prefix, windows / "System32", windows)))
    env = {**os.environ, "PATH": path, "PYTHONHASHSEED": "1", "SOURCE_DATE_EPOCH": str(EPOCH)}
    subprocess.run([*cmd, str(HERE / "terramore_gui.py")], check=True, env=env)

    exe = out / "dist" / f"{NAME}.exe"
    archive = out / "dist" / f"Secret_of_Terramore_{version().replace(' ', '_')}_github.zip"
    stamp = time.gmtime(EPOCH)[:6]
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for name, data in ((exe.name, exe.read_bytes()), ("README.txt", readme())):
            z.writestr(zipfile.ZipInfo(name, stamp), data, zipfile.ZIP_DEFLATED, 9)
    sums = "".join(f"{sha256(p)}  {p.name}\n" for p in (archive, exe))
    (out / "dist" / "SHA256SUMS.txt").write_text(sums, encoding="utf-8", newline="\n")
    print(f"Python {sys.version.split()[0]}, PyInstaller {importlib.metadata.version('pyinstaller')}")
    print(f"{exe.name}: {exe.stat().st_size} bytes\n{archive.name}: {archive.stat().st_size} bytes\n{sums}", end="")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
