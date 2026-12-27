# Secret of Terramore

Secret of Terramore is a fan hack for the SNES: Ark from Terranigma is the playable hero of Secret of Evermore, and he brings Terranigma's way of fighting with him. It is an alpha, so there may still be bugs.

**What is in this repository:** the source code of the *Secret of Terramore Builder*, the Windows program that makes the game out of your own two ROM files. The game's own changes are in the patch file `patch/evernigma.bps`. The remaining source code of the hack (the assembly code behind that patch) is not included (yet).

Most of the code is in the folder `tools/`. [Its overview](tools/README.md) explains every file there in one sentence.

## What you need

- Secret of Evermore (USA) as a ROM file
- Terranigma (Japan) as a ROM file (Tenchi Souzou)
- Windows

There are no ROMs here and no parts of them, and you will not get any from me. Please dump your own copies from original cartridges.

## How to use the builder

1. Download the ZIP file from the [releases page](https://github.com/LemonSDA/secret-of-terramore/releases) and unzip it, e.g. to your desktop.
2. Start `Secret of Terramore Builder.exe`.
3. Choose your Secret of Evermore file, then your Terranigma file.
4. Click "Build". The finished game is then in the same folder.

Play it with an emulator (e.g. Mesen, bsnes, Snes9x) or on your console with a flash cart. Controls, known bugs and tips are in the `README.txt` of the ZIP file.

## My virus scanner complains

Windows Defender reported the builder of Alpha 0.8.0 as `Trojan:Win32/Wacatac.H!ml`. I think this is a false alarm, but you should not have to believe that just because I say so.

Why this happens to programs like this one:

- The builder is written in Python and packed into a single `.exe` with [PyInstaller](https://pyinstaller.org). Such a file unpacks itself into a temporary folder and starts from there. Some malware is packed with the same tool, so scanners are suspicious of the pattern.
- The ending `!ml` means that the verdict comes from a machine-learning model. It says "this looks similar to something bad", not "this known virus was found".
- The program is not signed, and few people have downloaded it. Both count against it.

What you can do instead of trusting me:

- **Read the code.** Everything that is in the program is in this repository. The window is `builder/terramore_gui.py`, the build starts in `tools/build.py`, and [this overview](tools/README.md) says what the other files do. The builder makes no network connections; Python's network modules are not even packed into the program built here. It writes the finished game (and a log file after an error) into its own folder, and working files into the temporary folder of Windows.
- **Look at how the `.exe` is made.** GitHub builds it from this code, and everyone can read [the workflow](.github/workflows/build.yml).
- **Build it yourself and compare.** With the versions named in [BUILDING.md](BUILDING.md) you get the same file, byte for byte, as the one from GitHub. That is how you can tell that nothing else was put into it.
- **Do without the `.exe`.** The builder also runs directly from its source code, see [BUILDING.md](BUILDING.md).

Please do not switch off your virus scanner for this. If you are not sure, leave the `.exe` alone and use the way without it.

## Checking the SHA-256

A SHA-256 is a fingerprint of a file: if one byte is different, the whole number is different. In PowerShell:

```powershell
Get-FileHash "Secret_of_Terramore_Alpha_0.8.0_github.zip"
```

Compare the result with `SHA256SUMS.txt` of the release. Upper and lower case do not matter.

Alpha 0.8.0 exists as two different ZIP files. The program inside is packed differently, the game that comes out is the same.

| File | SHA-256 |
|---|---|
| `Secret_of_Terramore_Alpha_0.8.0.zip` (posted on Discord) | `a3e24167ba9d45bed9055f88fe45f880c70a696b6473bf0078e0cb876f5f48f1` |
| `Secret_of_Terramore_Alpha_0.8.0_github.zip` (built by GitHub) | `9b2f0924cc50e3c3b78f10cec5fb0b1786769c37b930c149ca30927f04b2ce50` |
| `Secret of Terramore Alpha 0.8.0.sfc` (the finished game) | `b8181995f330a7f47b4a901c1e5645f5376ec093c4398accd74edaba0e54eeb5` |

The builder checks the finished game against this number itself and only saves it if it matches.

## Questions and bugs

Please post them on our Discord: https://discord.gg/zctnGjE6NJ

## Legal

The source code of the builder is public under the [PolyForm Noncommercial License 1.0.0](LICENSE.md): you may read, use, change and share it for any noncommercial purpose. This license covers the code of the builder. It does not cover `patch/evernigma.bps`, and it gives you no rights to Secret of Evermore or Terranigma.

Secret of Evermore and Terranigma belong to their respective rights holders. This is an unofficial, non-commercial fan project. It is not connected to or endorsed by them.

The Lonely Halls arrangement is based on the cover by SiIvaGunner.
