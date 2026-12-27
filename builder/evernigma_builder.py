"""evernigma builder: makes the game from your own two ROM files.

    python evernigma_builder.py --soe "Secret of Evermore (USA).sfc" --tn "Tenchi Souzou (Japan).sfc" [--out evernigma.sfc]

Needs Python 3.10 or newer, nothing else. Nothing is uploaded; the package holds no data of either game.
"""
import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
TEXT = {
    "missing": ("Datei nicht gefunden: {}", "File not found: {}"),
    "soe_bad": ("Das ist nicht Secret of Evermore (USA) (Prüfsumme passt nicht): {}", "This is not Secret of Evermore (USA) (checksum differs): {}"),
    "tn_bad": ("Das ist nicht Terranigma / Tenchi Souzou (Japan) (Prüfsumme passt nicht): {}", "This is not Terranigma / Tenchi Souzou (Japan) (checksum differs): {}"),
    "header": ("Kopierer-Header entfernt: {}", "Copier header removed: {}"),
    "build_failed": ("Der Bau ist fehlgeschlagen:\n{}", "The build failed:\n{}"),
    "result_bad": ("Das Ergebnis weicht vom erwarteten ab (SHA-256 {}). Bitte melden.", "The result differs from the expected one (SHA-256 {}). Please report this."),
    "done": ("Fertig: {}", "Done: {}"),
    "out_locked": ("Die Datei lässt sich nicht schreiben (in einem anderen Programm geöffnet, z. B. im Emulator?): {}",
                   "The file cannot be written (open in another program, an emulator for example?): {}"),
}


def say(key, arg=""):
    de, en = TEXT[key]
    print(de.format(arg))
    print(en.format(arg))


def read_rom(path):
    p = Path(path)
    if not p.is_file():
        say("missing", path)
        sys.exit(2)
    data = p.read_bytes()
    if len(data) % 0x8000 == 512:          # copier header
        say("header", p.name)
        data = data[512:]
    return data


def main():
    ap = argparse.ArgumentParser(description="evernigma builder")
    ap.add_argument("--soe", required=True, help="Secret of Evermore (USA)")
    ap.add_argument("--tn", required=True, help="Terranigma / Tenchi Souzou (Japan)")
    ap.add_argument("--out", default="evernigma.sfc")
    a = ap.parse_args()
    info = json.loads((HERE / "package.json").read_text(encoding="utf-8"))
    soe, tn = read_rom(a.soe), read_rom(a.tn)
    if hashlib.sha256(soe).hexdigest() != info["soe_sha256"]:
        say("soe_bad", a.soe)
        return 2
    if hashlib.sha256(tn).hexdigest() != info["tn_sha256"]:
        say("tn_bad", a.tn)
        return 2
    # ignore_cleanup_errors: a file another process still has open must not stop a finished build
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        s, n = Path(t) / "soe.sfc", Path(t) / "tn.sfc"
        s.write_bytes(soe)
        n.write_bytes(tn)
        r = subprocess.run([sys.executable, str(HERE / "tools" / "build.py"), "--soe", str(s), "--tn", str(n), "--from-bps", str(HERE / "evernigma.bps"),
                            *(["--release"] if info.get("release") else [])],  # release or internal build
                           capture_output=True, text=True, cwd=HERE)
    if r.returncode:
        say("build_failed", (r.stdout + r.stderr)[-2000:])
        return 1
    rom = (HERE / "build" / "evernigma.sfc").read_bytes()
    sha = hashlib.sha256(rom).hexdigest()
    if sha != info["rom_sha256"]:
        say("result_bad", sha)
        return 1
    try:
        Path(a.out).write_bytes(rom)
    except OSError as e:  # a clear message instead of a traceback
        say("out_locked", f"{a.out} ({e})")
        return 1
    say("done", a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
