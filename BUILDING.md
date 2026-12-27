# Building it yourself

## The .exe (Windows)

You need [Git](https://git-scm.com) and [Python 3.14.0](https://www.python.org/downloads/release/python-3140/) (64-bit). Other versions of Python 3.14 should work too, but then the `.exe` is not the same byte for byte.

```powershell
git clone https://github.com/LemonSDA/secret-of-terramore.git
cd secret-of-terramore
py -3.14 -m venv .venv
.venv\Scripts\python -m pip install --require-hashes -r requirements-build.txt
.venv\Scripts\python builder\make_exe.py
```

The results are in `build\dist`: the `.exe`, the ZIP file and `SHA256SUMS.txt`. You need no ROM for this. To build again, choose another folder: `builder\make_exe.py build2`.

`requirements-build.txt` names fixed versions with their checksums, and the build uses a fixed date instead of the current time. GitHub builds with the same script, see `.github/workflows/build.yml`. So your ZIP file should have the same SHA-256 as the one from GitHub.

## Without any .exe

The builder is plain Python and needs no extra packages, only Python 3.10 or newer. First put the package folder together, then start the window:

```powershell
python builder\make_exe.py --package build\package
python builder\terramore_gui.py --pkg build\package
```

The finished game is written to the folder you are in. There is also a version for the command line:

```powershell
python build\package\evernigma_builder.py --soe "Secret of Evermore (USA).sfc" --tn "Terranigma (Japan).sfc" --out "Secret of Terramore.sfc"
```

The command line may work on Mac and Linux as well, but nobody has tested that yet.

## What is where

| Folder | Content |
|---|---|
| `builder/` | the window (`terramore_gui.py`), the command line (`evernigma_builder.py`), the script that makes the `.exe`, and the `README.txt` of the ZIP file |
| `tools/` | the rules: they read graphics, sounds, notes and values out of your two ROM files and convert them while the game is being built. `build.py` runs them, and [the overview](tools/README.md) explains each file |
| `src/` | addresses and tuning values shared by the rules and the patch, and the version line of the title screen |
| `music/` | a table with the measured pitches of the instruments |
| `patch/` | `evernigma.bps`, the changes to Secret of Evermore, and `package.json` with the checksums of the two ROMs and of the finished game |

How a build works:

1. The builder checks your two files by their SHA-256.
2. `tools/bps.py` applies the patch to Secret of Evermore. The places for everything that comes from Terranigma are still empty.
3. The rules compute that data from your Terranigma file and fill the empty places.
4. The finished game must have the SHA-256 in `patch/package.json`. Otherwise nothing is saved.

Good to know when you read the code:

- "evernigma" is the working title of the hack. "SoE" is Secret of Evermore, "TN" is Terranigma.
- This is the code of the builder of Alpha 0.8.0. For this repository its comments were tidied up and a few internal names were changed. The game that comes out is the same, bit for bit.
- Some comments and code paths belong to my own development setup (assembling the patch, test tools, listening to music drafts). The files they mention, for example `src/*.asm`, are not here, and the builder never uses these paths.
