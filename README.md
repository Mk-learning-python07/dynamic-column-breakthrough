# Dynamic Column Breakthrough Simulator

A simulator for two-component, non-isothermal adsorption
breakthrough in a packed column. Select two gases and an adsorbent, define the
operating conditions, and the simulator solves the coupled mass, momentum and
energy balances along the bed and plots the outlet response.

It runs entirely on your own machine, in your browser or as a desktop app, with
no account and no telemetry.

**▶ [Open it in your browser](https://mk-learning-python07.github.io/dynamic-column-breakthrough/)** — nothing to install; Windows, macOS,
Linux and ChromeOS.

**Current release: `2026.09v6`** — Basic and Advanced modes, four thermal modes,
an automatic run length and a corrected mass-balance report; the last desktop
release. See
the [release notes](https://github.com/Mk-learning-python07/dynamic-column-breakthrough/releases/latest).

**Full documentation is available in the [Wiki](https://github.com/Mk-learning-python07/dynamic-column-breakthrough/wiki).**

---

## Two ways to run it

### In your browser

Open **[https://mk-learning-python07.github.io/dynamic-column-breakthrough/](https://mk-learning-python07.github.io/dynamic-column-breakthrough/)** in a recent Chrome, Edge, Firefox or Safari.

The page loads once (about 3 MB) and then runs inside the tab. The solver is the
same C engine as the desktop app, compiled to WebAssembly, so results match the
desktop app to solver precision and a typical run takes under two seconds. Every
feature of the desktop app is there: all presets, charts and exports, saving and
loading cases, and overlaying your own measurements.
Nothing you enter or upload is sent anywhere: there is no server behind the page
to send it to. Saved cases go to your Downloads folder, and the case library is
kept in your browser's own storage on your computer.

### Desktop app

The same simulator as a program you keep, for working without an internet
connection or where your institution prefers installed software.

2026.09v6 is the last desktop release. Later versions (v7, with water and more
components) move to a hosted API behind the web interface; the v6 desktop app
keeps working and reads its own case files.

1. Go to [Releases](https://github.com/Mk-learning-python07/dynamic-column-breakthrough/releases)
   and download `BreakthroughSimulator-windows.exe` (about 245 MB) for
   Windows 10/11, or `BreakthroughSimulator-linux-x86_64.tar.gz` for 64-bit
   Linux with glibc 2.28 or newer (Ubuntu 20.04, Debian 10, RHEL 8 and later).
   There is no macOS download: use the web version there.
2. Windows: double-click the `.exe`. Linux: `tar -xzf` the file, then run
   `./run-breakthrough-simulator.sh` inside the extracted folder. Your browser opens at `http://127.0.0.1:8000` after a
   few seconds, or on the next free port if 8000 is already in use.

Nothing is installed: no administrator rights are requested, and no registry
keys, services or startup entries are created. Deleting the file removes the
application completely. Closing the browser tab shuts down the background
process within about half a minute.

On first run, Windows displays *"Windows protected your PC"* because the build
is not code-signed; click **More info → Run anyway**. The app also takes a few
seconds on each launch while roughly 200 MB of Python and scientific libraries
unpack. Both are covered in
[Troubleshooting](https://github.com/Mk-learning-python07/dynamic-column-breakthrough/wiki/Troubleshooting).

**Verify your download** against the `SHA256SUMS` published with each release:

```
certutil -hashfile BreakthroughSimulator-windows.exe SHA256        (Windows)
sha256sum BreakthroughSimulator-linux-x86_64.tar.gz                (Linux)
```

## What it does

The simulator models a single packed column fed with a binary gas mixture, with
CO₂/N₂ post-combustion capture as the reference case, in either operating mode:

- **Adsorption (breakthrough).** The bed starts clean, and the concentration and
  temperature fronts are followed until they reach the outlet.
- **Desorption (purge).** The bed starts at equilibrium with the feed and is
  purged at the same flow, temperature and pressure with $`y_1=0`$.

Six state variables are resolved in every cell: the gas-phase mole fraction,
total pressure, gas temperature, wall temperature, and the adsorbed loading of
each component. Because the wall carries its own energy balance and thermal
mass, the temperature response persists well beyond the passage of the
concentration front.

## Features

**Physics**

- Coupled mass, momentum and energy balances with a separate wall energy
  balance, in four **thermal modes**: non-isothermal (bed, wall, ambient),
  insulated, ideal adiabatic and isothermal
- **13 isotherm models** per component: Linear, Langmuir (SSL), Dual-Site
  Langmuir, Dual-Site Langmuir-Freundlich, Dual-Site BET, Toth, Sips/Hill,
  Freundlich, Anti-Langmuir, Quadratic, BET, Type V, Sips+Henry
- Mixture equilibrium by **IAST** (any model) or **extended-Langmuir
  competitive** mixing (SSL/DSL only); each preset carries its own rule; the
  Zeolite 13X default and CALF-20 use competitive mixing
- Feed composition across its full range, with the flow entered in
  SLPM, SCCM, NLPM, NmL/min, SCFH, SCFM (editable reference $`T`$, $`P`$), LPM,
  mL/min, m³/h, mol/s or mmol/min — or directly as the interstitial velocity $`v_0`$
- **4 axial-dispersion correlations** (Ruthven Ch. 7), each evaluated at the
  operating point before you choose, or your own $`D_L`$; Ruthven's basic
  correlation, Eq. 7.6, is the default
- **5 mass-transfer modes**: macropore, film, micropore, combined
  (resistances in series, individually selectable), or a directly entered LDF
  constant
- **Ergun or Darcy** momentum balance, with $`Re_p`$ reported for every run so
  you can judge whether neglecting the inertial term is justified
- 12 selectable gases, with noble gases treated as non-adsorbing
- **5 adsorbent presets**, each citing the source of its parameters. Zeolite
  13X, Activated Carbon and CALF-20 also carry published bed and particle
  properties; Mg-MOF-74 and UTSA-16 provide **isotherm parameters only**, so
  their physical properties must be set for your own material, and the app
  notes this when either is selected

**Interface**

- **Basic and Advanced modes**: Basic shows what a breakthrough needs (material,
  gases, feed, column, the common isotherms, thermal mode, mass-transfer rate),
  starts isothermal and sets the run length automatically; Advanced shows every
  input. Hidden inputs keep their values and are listed at the end of each step
- For a new material: energies in J/mol or kJ/mol, loadings in mmol/g, b at a
  reference temperature converted to b₀, inner diameter and packed mass as inputs
- Two pages: a six-step Inputs walk-through with live input checks, and
  Results; built-in guide and tour in both modes; seven colour palettes in light
  and dark, one of them colour-blind safe
- Live isotherm preview while you edit parameters: both pure-component
  isotherms at the feed temperature and at a chosen offset, with the feed
  partial pressures marked
- Explanations on demand: notes behind (i) buttons and field descriptions on
  hover, so the input steps stay uncluttered
- Works fully offline; fonts and equation rendering ship with the app

**Numerics**

- Finite-volume discretisation with WENO reconstruction, upwinded by the local
  flow direction (6N coupled ODEs), robust on demanding cases including brief
  flow reversal at start-up
- A compiled C engine: SUNDIALS CVODE (implicit BDF) with a banded LU solver
  and stability-limit detection; a run that stalls is restarted at order 4. The
  same engine runs in the desktop app and, as WebAssembly, in the browser, 7–31×
  faster than the earlier Python engine
- The Python engine (CVODE with SuperLU_MT, retried with SciPy LSODA and BDF if
  it fails to converge) stays in the desktop app for comparison
  (`BT_ENGINE=py`); any run completed by a fallback is flagged, since the
  fallbacks do not enforce non-negativity
- Inputs that make the bed pressure drop too small to resolve are flagged before
  the run, with the inputs to change
- An automatic run length: the run continues until the outlet reaches the feed
  (or the bed is clean) and the temperatures settle, so the final loading
  matches the isotherm
- A built-in suite of 170 engine self-checks passes on both engines for every
  published build

**Working with results**

- A results summary with breakthrough time, the amount captured by breakthrough
  (mmol/g), loadings against equilibrium, the temperature extreme and a
  *Solver checks* line; a list of this session's runs, erased when the tab closes
- Breakthrough curves, normalised molar flow, temperature profiles, pressure,
  outlet flow, loading and wall temperature — against real time, dimensionless
  τ or time per gram of adsorbent (min/g), opening on the front, with a time
  play slider and legends placed automatically clear of the data
- Every run verified two ways for each component: accumulated loading against
  the isotherm at feed conditions, and mole conservation across the column
- All dimensionless groups computed and reported for every run
- Save and reload complete cases as JSON; export a formatted report with
  equations, figures and citations
- Overlay your own measured data (`.csv` / `.xlsx`) and score it with RMSE, MAE
  and R² — outlet flow in the same unit as the feed (or any listed unit) and
  thermocouples in °C, K or °F, converted on upload; the template is written in
  the units you choose
- Reduce a measured breakthrough run to its equilibrium loading by mass balance,
  with every equation shown, and compare it with the mixing rule the run uses

## Documentation

| Page | |
|---|---|
| [Using the App](https://github.com/Mk-learning-python07/dynamic-column-breakthrough/wiki/Using-the-App) | Quick start, every tab, saving cases, reports, overlaying your data |
| [The Model](https://github.com/Mk-learning-python07/dynamic-column-breakthrough/wiki/The-Model) | Governing equations, dimensionless groups, numerics, verification |
| [Isotherm Models](https://github.com/Mk-learning-python07/dynamic-column-breakthrough/wiki/Isotherm-Models) | All thirteen models, IAST and competitive mixing |
| [Mass Transfer](https://github.com/Mk-learning-python07/dynamic-column-breakthrough/wiki/Mass-Transfer) | LDF, resistances in series, the five modes |
| [Adsorbent Presets](https://github.com/Mk-learning-python07/dynamic-column-breakthrough/wiki/Adsorbent-Presets) | The five material presets, the validation case and their sources |
| [Limitations](https://github.com/Mk-learning-python07/dynamic-column-breakthrough/wiki/Limitations) | What it does not model |
| [Privacy and Security](https://github.com/Mk-learning-python07/dynamic-column-breakthrough/wiki/Privacy-and-Security) | What runs on your machine, and source availability |
| [Troubleshooting](https://github.com/Mk-learning-python07/dynamic-column-breakthrough/wiki/Troubleshooting) | SmartScreen, antivirus, checksums, solver messages, startup failures |
| [References](https://github.com/Mk-learning-python07/dynamic-column-breakthrough/wiki/References) | Every source, and how to cite |

## Before you rely on it

- **Dry basis only** — water vapour and humidity co-adsorption are not modelled.
- **Intended for education and exploratory analysis.** Validate results against
  your own data and apply engineering judgement before using them in design. The
  author accepts no liability for results applied beyond that purpose.

Full list: [Limitations](https://github.com/Mk-learning-python07/dynamic-column-breakthrough/wiki/Limitations).

## Privacy

The web version is a set of static files served by GitHub Pages. Loading the
page means GitHub sees your IP address, as with any website; after that every
calculation runs inside your browser tab and nothing you enter or upload leaves
your computer. The web version makes no update check.

The desktop application runs locally, bound to `127.0.0.1`, and cannot be reached from
your network or the internet. There are no accounts, analytics or tracking. The
only outbound request is optional: if you enable update checks, the app asks
`api.github.com` once a week for the latest version number, and nothing else is
sent. Update checks are off until you opt in, and the app never downloads or
runs code on its own.

See [PRIVACY.md](PRIVACY.md) and [SECURITY.md](SECURITY.md).

## Source code

Everything is in this repository: the engine, the C core, the web version, the
interface, the tests and the build scripts. The layout:

| Path | What it is |
|---|---|
| `bt_engine.py` | The column model in Python: isotherms, mixture equilibrium, mass transfer, the method-of-lines right-hand side, the solver driver, post-processing and the `--verify` self-test |
| `core/` | The same model in C99 (the default engine): case builder, right-hand side, Jacobian set-up, CVODE driver and post-processing, with the SUNDIALS 7.9.0 subset it uses in `core/third_party/` |
| `bt_core_bridge.py` | Loads the C library and runs a case on it from Python |
| `bt_server.py` | The desktop app's local server (FastAPI), bound to `127.0.0.1` |
| `bt.html`, `static/`, `vendor/` | The interface, shared by the desktop app and the web version; bundled KaTeX, SheetJS and fonts |
| `web/` | The web version: the WebAssembly loader, the Web Worker, and JavaScript twins of the Python request and result code |
| `tools/` | Builds the web version and its generated data |
| `tests/` | Gates comparing the C engine with Python, WebAssembly with native, JavaScript with Python, and browser sweeps; results and the procedure in `tests/CHECKPOINTS.md` |
| `autochecks/` | Headless checks of the engine, the server and the interface code |
| `validation/` | One script per paper that runs the simulator on its published inputs, the generated comparison `VALIDATION.md`, and the papers' data (digitised or from supporting information). The data stay in this private repository and are not distributed: copyright is not cleared and no decision on sharing has been taken; the list of papers and the results are what is shared |
| `build_exe.py`, `build.sh`, `build.bat`, `build_macos.command` | Desktop builds (PyInstaller) |
| `wiki/`, `publish-wiki.sh`, `publish-web.sh` | The wiki source and the scripts that publish the wiki and the web version |

### Running from source

Python 3.13 with the packages in `requirements.txt` (`scikit-sundae` is the
SUNDIALS binding; conda-forge or pip):

```
pip install -r requirements.txt
python bt_engine.py --verify          # 144 checks, must all pass
python bt_server.py                   # opens http://127.0.0.1:8000
```

The C engine is used when its library is built; without it the app runs the
Python engine and says so.

```
bash core/build.sh                                   # Linux / macOS, with gcc or clang
pip install ziglang && bash core/build_windows.sh    # Windows DLL (Git Bash), or cross-built anywhere
```

The web version, served locally:

```
pip install ziglang
python tools/build_web.py --wasm      # builds web/engine/bt_core.wasm and dist-web/
python -m http.server -d dist-web 8090
```

Desktop builds: `python build_exe.py` (see `BUILD.md` and `PACKAGING.md`). The
test gates and how to run them: `tests/CHECKPOINTS.md`.

## Licence

The software is released under the [MIT License](LICENSE); the documentation,
including the wiki, under [CC BY 4.0](LICENSE-DOCS.md). Bundled components keep
their own licences (SUNDIALS, KaTeX, SheetJS, and the Inter and IBM Plex Mono
fonts in this repository; Python, NumPy, SciPy, scikit-sundae, SuperLU_MT,
FastAPI and uvicorn in the desktop app; the Zig compiler runtime, wasi-libc and
mingw-w64 start-up code linked into the C engine builds); full attributions are in the app
under **Credits** (footer, or the **Case** menu).

## Citation

> Anand, M. (2026). *Dynamic Column Breakthrough Simulator* (version 2026.09v6)
> [computer software]. https://github.com/Mk-learning-python07/dynamic-column-breakthrough

Please also cite the sources underlying the preset and theory your results
depend on, listed under
[References](https://github.com/Mk-learning-python07/dynamic-column-breakthrough/wiki/References).

---

Developed by **Muthukrishnan Anand**, with Claude (Anthropic) as co-author of the
code: the C engine, the web version and much of the Python were written with it.
Bug reports and questions are welcome:
[open an issue](https://github.com/Mk-learning-python07/dynamic-column-breakthrough/issues).
