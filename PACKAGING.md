# Packaging & Release — Linux and macOS

Applies to `BreakthroughSimulator` v2026.09vN. Windows is already covered by
`RELEASE.md`; this file is the cross-OS half.

```
ONE RULE ABOVE ALL — asset names
  static/js/13-updates.js updPickAsset() matches, in order:
    windows : /win(dows)?/i   /\.exe$/i        /\.msi$/i
    macos   : /mac(os)?|osx|darwin/i   /\.dmg$/i   /\.app\.zip$/i
    linux   : /linux/i        /\.appimage$/i   /\.tar\.gz$/i
  An asset that matches none of these makes the in-app update panel say
  "No build listed for your platform" — silently. Nothing else breaks.
```

---

## 0. Before either build

Build on the target OS. PyInstaller does not cross-compile. Build the C core
first (`bash core/build.sh`; on Windows `bash core/build_windows.sh` with
`pip install ziglang`): `build_exe.py` refuses to build without it.

```
python bt_engine.py --verify        # 144 checks, must pass
python build_exe.py --check         # preflight only, must be clean
```

Match the shipping environment to the Windows one or the solver behaves
differently (SuperLU_MT is a compiled dependency):

```
python 3.13.15 · numpy 2.5.3 · scipy 1.18.0 · scikit-sundae 1.1.3
conda create -n bt python=3.13
conda install -c conda-forge scikit-sundae numpy scipy fastapi uvicorn pyinstaller
```

Confirm at runtime — the first line of every solve prints it:

```
[env] Linux x86_64 | python ... | numpy ... | scipy ... | sksundae ... | blas ...
```

Bump `APP_VERSION` in `static/js/01-constants.js` **before** building, or the
update panel compares against the wrong version.

---

## 1. Linux

### 1.1 Build

```
./build.sh                    verify + build
./build.sh --clean            clean first
./build.sh --package          verify + build + stage + tar.gz + sha256
./build.sh --check            preflight only
```

`build.sh` finds Anaconda/Miniconda/Miniforge, activates the `btapp`
environment, runs `bt_engine.py --verify`, aborts if that fails, then calls
`build_exe.py` with anything else you passed. Override with
`BT_CONDA_ENV=name` / `BT_CONDA_ROOT=/path`.

Copied the sources over from Windows? The exec bit does not survive, and the
line endings may not either:

```
bash build.sh ...                  # works regardless
chmod +x build.sh                  # or fix it once
sed -i 's/\r$//' build.sh          # only if `file build.sh` says CRLF
```

A CRLF shebang fails with `bad interpreter: /usr/bin/env bash^M`, which does
not look like a line-ending problem — check `head -1 build.sh | cat -A`.
Scripts inside a freshly built `dist/` are fine; `build_exe.py` sets their
mode, and `--package` prints the rwx bits from inside the tarball.

By hand:

```
conda activate btapp && python bt_engine.py --verify && python build_exe.py
```

Linux defaults to `--onedir` (pass `--onefile` to override). `--onefile`
re-extracts ~95 MB to `/tmp` on every launch — do not ship it.

Result:

```
dist/
  BreakthroughSimulator/             <- app dir: binary + _internal/   REQUIRED
  run-breakthrough-simulator.sh      <- launcher; setsid-detaches from a terminal
  install.sh                         <- writes the menu entry with ABSOLUTE paths
  BreakthroughSimulator.desktop.in   <- template, Exec=__EXEC__ Icon=__ICON__
  app-icon-256.png
```

The bare binary alone is **broken** — it needs `_internal/` beside it.

The `.desktop` file is a `.in` **template** on purpose: freedesktop requires
`Exec` and `Icon` to be absolute paths (or a binary on `$PATH` / an icon-theme
name), and the install location is unknown at build time. `install.sh` fills
them in against wherever the user unpacked the folder and writes
`~/.local/share/applications/breakthrough-simulator.desktop`. Shipping a
relative-path `.desktop` produces a menu entry that silently does nothing.

### 1.2 Stage and tar

GitHub release assets are files only — no folders.

```
cd dist
STAGE=BreakthroughSimulator-linux-x86_64
mkdir -p "$STAGE"
cp -r BreakthroughSimulator run-breakthrough-simulator.sh install.sh \
      BreakthroughSimulator.desktop.in app-icon-256.png "$STAGE"/
tar -czf "$STAGE.tar.gz" "$STAGE"
```

`cp -r` and `tar` both preserve the exec bit — check it survived before
uploading, a non-executable launcher is the most common packaging failure:

```
tar -tvzf "$STAGE.tar.gz" | grep -E 'run-breakthrough|install.sh|/BreakthroughSimulator$'
   -> all three must show rwxr-xr-x
```

`-x86_64` or `-aarch64` — one tarball per architecture, both matching `/linux/i`.

### 1.3 Smoke test the tarball, not the build tree

```
TB=$(find ~ -name 'BreakthroughSimulator-linux-*.tar.gz' -printf '%T@ %p\n' \
     | sort -rn | head -1 | cut -d' ' -f2-)
cd /tmp && rm -rf smoke && mkdir smoke && cd smoke
tar -xzf "$TB"
cd BreakthroughSimulator-linux-x86_64
./run-breakthrough-simulator.sh
```

(Resolve the tarball path — do not paste a `~/.../` placeholder; `tar` fails
with `Cannot open: No such file or directory` and every later line fails too.)

Check: browser opens on its own · page is styled (that proves `/static` and
`/vendor` are bundled) · base case runs and draws charts · Export Report opens
a tab with equations and figures · closing the tab stops the process.

Then the menu entry. `install.sh` bakes ABSOLUTE paths into the entry, so it
**refuses to register a folder sitting in `/tmp`** — the entry would point at a
folder that is gone after a reboot. Relocate first:

```
./install.sh --copy-to "$HOME/.local/share"   # copies, then installs from there
./install.sh                                  # install from a permanent folder
./install.sh --force                          # register /tmp anyway (testing only)
./install.sh --uninstall                      # remove the entry only
./install.sh --uninstall --purge              # + delete the folder and logs (asks)
./install.sh --uninstall --purge --yes        # + delete without asking
```

`--uninstall` reads the installed entry's `Path=` line, so it removes whatever
that entry points at — including an old copy registered from `/tmp`, even if
you are running it from a different folder.

Launch it from the application menu, not from the shell, and confirm the log's
`exe=` line points at the permanent folder — not `/tmp/smoke/...`:

```
grep -m1 'exe=' logs/app.log
```

Log location, for reference — a `--onedir` build writes to the **distribution
root**, beside the launcher, not inside the app subfolder:

```
BreakthroughSimulator-linux-x86_64/
  logs/app.log                          <- here
  BreakthroughSimulator/{BreakthroughSimulator,_internal/}
```

If that folder is read-only it falls back to
`~/.local/state/BreakthroughSimulator/app.log`. The startup banner prints the
path it actually used.

If `run-breakthrough-simulator.sh` fails, it tells you which path it could not
execute. The three causes, in order of likelihood:

```
"is missing or not executable"   exec bit lost (unzipped instead of tar, or
                                 copied over a filesystem without permissions)
                                 -> chmod +x run-breakthrough-simulator.sh \
                                           BreakthroughSimulator/BreakthroughSimulator
"cannot execute: required file not found"   -> shebang/loader mismatch, i.e.
                                 wrong architecture for this machine
"GLIBC_2.XX not found"           -> built on a newer distro than this one (§1.4)
```

### 1.4 glibc

PyInstaller links the build host's glibc. Build on the **oldest** distro you
intend to support — a 22.04 build runs on 24.04, the reverse dies with
`GLIBC_2.38 not found`. State the build distro in the release notes.

### 1.5 AppImage (optional)

Only if you want a true single-file Linux download. `.appimage` already
matches `updPickAsset`. Wrap the `--onedir` tree with `linuxdeploy` +
`appimagetool`; name it `BreakthroughSimulator-linux-x86_64.AppImage`.
Not required — the tarball is the supported path.

---

## 2. macOS

### 2.1 Build

```
python build_exe.py
```

macOS keeps `--onefile --windowed` and uses `app.icns`.

```
dist/
  BreakthroughSimulator.app        <- ship THIS
  BreakthroughSimulator            <- raw unix executable, do not ship
```

`app.icns` must exist. Without it PyInstaller tries to convert `app.ico`,
which needs Pillow and fails the build.

Logs land **next to** the `.app`, not inside it, falling back to
`~/Library/Logs/BreakthroughSimulator/app.log`.

`./build_macos.command` is the entry point on a Mac -- double-clickable in
Finder, no conda required: it finds an interpreter with the dependencies or
builds `.venv-bt/` beside itself and pip-installs them, then hands off to
`build.sh` with `BT_PYTHON` set. If the exec bit was lost copying the folder
across, `bash build_macos.command` works and `chmod +x build_macos.command`
fixes it permanently.

`build.sh --package` does all of 2.1 and 2.2 in one step on macOS: it
detects Darwin, builds, zips the bundle with `ditto`, checks that
`Contents/MacOS/BreakthroughSimulator` is executable, writes the `.sha256`
with `shasum` (macOS has no `sha256sum`), and prints the Gatekeeper warning
and the quarantined smoke test. The manual steps below are what it runs, kept
here for when you need to do one of them on its own.

### 2.2 Zip it with ditto, never with zip

A plain `zip` destroys the symlinks and the exec bit inside a bundle and the
result will not launch.

```
cd dist
ditto -c -k --keepParent BreakthroughSimulator.app \
      BreakthroughSimulator-macos-arm64.app.zip
```

`-arm64` or `-x86_64`. Build each on its own hardware; Rosetta-built x86_64
runs on Apple Silicon but starts slowly.

Both `macos` and `.app.zip` match `updPickAsset` — belt and braces.

### 2.3 Gatekeeper

The build is unsigned, so a downloaded copy is quarantined and macOS reports
it as damaged. Two options:

```
ad-hoc sign (removes "damaged", still shows the unidentified-developer prompt)
  codesign --force --deep --sign - dist/BreakthroughSimulator.app
  codesign --verify --deep --strict --verbose=2 dist/BreakthroughSimulator.app

proper (needs a paid Developer ID — only if you get one)
  codesign --force --options runtime --timestamp --sign "Developer ID Application: NAME (TEAMID)" …
  xcrun notarytool submit … --wait && xcrun stapler staple dist/BreakthroughSimulator.app
```

Ad-hoc signing is enough for a research tool. Put the user-side escape hatch
in the release notes verbatim:

```
xattr -dr com.apple.quarantine /Applications/BreakthroughSimulator.app
```

On macOS 14 Sonoma and earlier, right-click the app → Open → Open also works.
macOS 15 Sequoia removed that bypass: there the user must go to System
Settings → Privacy & Security and click "Open Anyway". Name the route that
matches the versions you expect people to be on, or give the `xattr` line,
which works on all of them.

### 2.4 Smoke test from a quarantined copy

Test the `.app.zip` after a real download (or `xattr -w com.apple.quarantine`
on it), not the freshly built bundle — the build tree is never quarantined,
so it hides exactly the failure your users will hit.

---

## 3. Checksums

Run this on a folder holding **only** the final assets. Pointing
`make_checksums.py` at `dist/` hashes every file in `_internal/` too.

```
mkdir -p release && cd release
cp ../dist/BreakthroughSimulator-linux-x86_64.tar.gz .
cp ../dist/BreakthroughSimulator-macos-arm64.app.zip .
cp ../dist/BreakthroughSimulator-windows.exe .
cp ../requirements-lock.txt .
python ../make_checksums.py .
python ../make_checksums.py . --check
```

One `SHA256SUMS` per release covering **all** platforms —
`updSums()` looks for exactly `/^SHA256SUMS/i`.

---

## 4. Upload

```
gh release create v2026.09vN \
  release/BreakthroughSimulator-windows.exe \
  release/BreakthroughSimulator-linux-x86_64.tar.gz \
  release/BreakthroughSimulator-macos-arm64.app.zip \
  release/SHA256SUMS \
  release/requirements-lock.txt \
  --title "v2026.09vN" --notes-file RELEASE-NOTES.md --latest
```

GitHub auto-attaches two "Source code" archives of the repository at the
release tag; with the source published, they are the matching source.

### Release notes

`RELEASE-NOTES.md` in the repository root is the release description, written
to be pasted into GitHub as it stands. Keep it as the single copy -- a second
version in this file drifts, and the one that drifts is always the one someone
reads. Check three things in it before pasting:

- the asset names match what you actually attached (architecture included);
- the macOS section is deleted if no macOS build is attached;
- the Linux line names the distribution it was built on, so the glibc floor is
  explicit.

The user-facing commands, condensed, in case you need them elsewhere:

```
Linux   tar -xzf BreakthroughSimulator-linux-x86_64.tar.gz
        cd BreakthroughSimulator-linux-x86_64
        ./run-breakthrough-simulator.sh        # starts it, browser opens
        ./install.sh --copy-to "$HOME/Applications"   # optional: menu entry
        (built on Ubuntu XX.XX -- needs glibc >= that release)

macOS   unzip, drag BreakthroughSimulator.app to /Applications, then
        xattr -dr com.apple.quarantine /Applications/BreakthroughSimulator.app
        (macOS 14 and earlier: right-click -> Open -> Open also works.
         macOS 15 Sequoia: System Settings -> Privacy & Security -> Open Anyway.)
        Unsigned by design; verify with SHA256SUMS.

Verify  shasum -a 256 -c SHA256SUMS      (certutil -hashfile <file> SHA256 on Windows)
```

---

## 5. Post-release check

```
[ ] update panel on each OS offers ITS OWN asset, not another platform's
[ ] at version parity the panel shows NOTHING
[ ] downloaded hash == SHA256SUMS
```

---
