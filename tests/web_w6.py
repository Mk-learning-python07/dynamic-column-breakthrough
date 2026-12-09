"""W6: functional sweep of the browser build in a real browser (Playwright, Chromium), served over http from dist-web/
with every request outside the page's own origin blocked (offline).

  per preset (5) x mode (ads, des): run; tiles and trust line filled; every chart drawn (canvas not blank);
  Mass balance, Computed params, Raw data, Case library, Logs tabs filled; no page error;
  then: chart PNG + CSV downloads, results CSV, formatted report (opens), save case (download) -> load it back
  (inputs restored), validation upload (fixture CSV) -> validation tab filled, NIST Cp check, isotherm preview,
  each MTC mode runs, Darcy/Ergun switch runs, tour start/end, theme toggle, pre-flight block on a bad input,
  light/dark screenshots.
Run: python tools/build_web.py && python tests/web_w6.py [OUTDIR for screenshots]
"""
import asyncio
import json
import os
import socket
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUTDIR = sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp()
os.makedirs(OUTDIR, exist_ok=True)
from playwright.async_api import async_playwright

fails, notes = [], []


def check(ok, msg):
    print(("PASS " if ok else "FAIL ") + msg, flush=True)
    if not ok:
        fails.append(msg)


def free_port():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p


PORT = free_port()
SUB = 'dynamic-column-breakthrough'   # served under a sub-path, as GitHub Pages serves a project site
SITE = tempfile.mkdtemp()
os.symlink(os.path.join(ROOT, 'dist-web'), os.path.join(SITE, SUB))
srv = subprocess.Popen([sys.executable, '-m', 'http.server', str(PORT), '--bind', '127.0.0.1', '-d', SITE],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(1.0)
ORIGIN = f'http://127.0.0.1:{PORT}'
BASE = f'{ORIGIN}/{SUB}'

PRESETS = ['zeolite13x_co2n2', 'mgmof74_co2n2', 'csac_co2n2', 'utsa16_co2n2', 'calf20_co2n2']
CHARTS = ['chartYout', 'chartFlowRatio', 'chartTemp', 'chartP', 'chartV', 'chartQ', 'chartTw']


async def idle(pg, limit=300):
    for _ in range(limit * 4):
        if await pg.evaluate('document.getElementById("runBtn").style.display') != 'none':
            return True
        await pg.wait_for_timeout(250)
    return False


async def run(pg):
    t0 = time.time()
    await pg.evaluate('runSimulation()')
    ok = await idle(pg)
    return ok, time.time() - t0


async def drawn(pg, cid):
    return await pg.evaluate(f'''(() => {{
        const host = document.getElementById("{cid}"); if (!host) return "missing";
        const cv = host.tagName === "CANVAS" ? host : host.querySelector("canvas"); if (!cv) return "no canvas";
        const ctx = cv.getContext("2d"); const d = ctx.getImageData(0, 0, cv.width, cv.height).data;
        let first = null, diff = 0; for (let i = 0; i < d.length; i += 4 * 97) {{ const v = d[i] + 256 * d[i+1] + 65536 * d[i+2] + 1e7 * d[i+3];
          if (first === null) first = v; else if (v !== first) diff++; }}
        return diff > 20 ? "ok" : "blank"; }})()''')


async def tab(pg, name):
    await pg.evaluate(f'showTab("{name}", document.querySelector(".tab[onclick*=\\"{name}\\"]"))')
    await pg.wait_for_timeout(400)


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        ctx = await b.new_context(viewport={'width': 1366, 'height': 900}, accept_downloads=True)
        blocked = []

        async def gate(route):
            if route.request.url.startswith(BASE + '/'):
                await route.continue_()
            else:
                blocked.append(route.request.url); await route.abort()
        await ctx.route('**/*', gate)
        pg = await ctx.new_page()
        errs = []
        pg.on('pageerror', lambda e: errs.append(str(e)))
        pg.on('console', lambda m: errs.append('console: ' + m.text) if m.type == 'error' else None)
        await pg.goto(BASE + '/')
        await pg.wait_for_timeout(2500)
        await pg.screenshot(path=os.path.join(OUTDIR, 'inputs_light.png'))
        app = await pg.evaluate('(() => { const a = document.getElementById("v5AppBtn"); return a ? a.href : ""; })()')
        check(app.endswith('/dynamic-column-breakthrough/releases/latest'), f"Desktop app link in the header ({app})")

        for preset in PRESETS:
            for mode in ('ads', 'des'):
                await pg.evaluate(f'document.getElementById("presetSel").value = "{preset}"; applyPreset("{preset}")')
                await pg.evaluate(f'document.getElementById("simMode").value = "{mode}"; '
                                  'document.getElementById("simMode").dispatchEvent(new Event("change"))')
                await pg.wait_for_timeout(300)
                ok, dt = await run(pg)
                got = await pg.evaluate('!!(simData && simData.out && simData.out.time.length)')
                tiles = await pg.evaluate('document.getElementById("v5Tiles") ? document.getElementById("v5Tiles").innerText.length : 0')
                await tab(pg, 'charts')
                chart_state = {c: await drawn(pg, c) for c in CHARTS}
                bad = {c: s for c, s in chart_state.items() if s != 'ok'}
                fill = {}
                for t, el in (('results', 'mbCards'), ('params', 'paramsTable'), ('data', 'dataTable'), ('logs', 'logsFullList')):
                    await tab(pg, t)
                    fill[t] = await pg.evaluate(f'document.getElementById("{el}") ? document.getElementById("{el}").innerText.length : 0')
                warns = await pg.evaluate('JSON.stringify((simData && simData.meta.warnings) || [])')
                check(ok and got and tiles > 50 and not bad and min(fill.values()) > 50,
                      f"{preset} {mode}: run {dt:.1f}s, tiles {tiles} chars, charts {'all drawn' if not bad else bad}, "
                      f"tabs {fill}, warnings {json.loads(warns) and [w[:40] for w in json.loads(warns)]}")
                if preset == 'zeolite13x_co2n2' and mode == 'ads':
                    await tab(pg, 'charts')
                    await pg.screenshot(path=os.path.join(OUTDIR, 'results_13x_ads.png'))

        # exports on the last run
        await tab(pg, 'charts')
        for fn, label in (('downloadChart("chartYout")', 'chart PNG'), ('downloadChartCSV("chartYout")', 'chart CSV'),
                          ('downloadCSV()', 'results CSV')):
            try:
                async with pg.expect_download(timeout=8000) as dl:
                    await pg.evaluate(fn)
                d = await dl.value
                path = os.path.join(OUTDIR, d.suggested_filename); await d.save_as(path)
                check(os.path.getsize(path) > 200, f"{label} download: {d.suggested_filename} ({os.path.getsize(path)} bytes)")
            except Exception as e:
                check(False, f"{label} download: {e}")
        try:
            async with ctx.expect_page(timeout=10000) as newp:
                await pg.evaluate('generateFormattedReport()')
            rp = await newp.value
            await rp.wait_for_load_state()
            txt = await rp.evaluate('document.body.innerText.length')
            check(txt > 2000, f"formatted report opens ({txt} chars)")
            await rp.close()
        except Exception as e:
            check(False, f"formatted report: {e}")

        # save case -> load it back
        await pg.evaluate('document.getElementById("reportName").value = "web check case"')
        await pg.evaluate('document.getElementById("y_Feed").value = "0.37"')
        async with pg.expect_download(timeout=8000) as dl:
            await pg.evaluate('saveReport()')
        d = await dl.value
        case_path = os.path.join(OUTDIR, d.suggested_filename); await d.save_as(case_path)
        lib = await pg.evaluate('(JSON.parse(localStorage.getItem(Object.keys(localStorage).find(k => /lib/i.test(k))) || "[]") || []).length')
        check(d.suggested_filename == 'web_check_case.json' and lib >= 1, f"save case downloads {d.suggested_filename}; case library has {lib}")
        await pg.evaluate('document.getElementById("y_Feed").value = "0.11"')
        await pg.set_input_files('#reportFileInput', case_path)
        await pg.wait_for_timeout(1500)
        for sel in ('.fmt-modal button', '#fmtChooseBtn'):
            pass
        y = await pg.evaluate('document.getElementById("y_Feed").value')
        check(abs(float(y) - 0.37) < 1e-9, f"load case restores inputs (y_Feed {y})")

        # experimental validation upload
        await pg.evaluate('document.getElementById("presetSel").value = "zeolite13x_co2n2"; applyPreset("zeolite13x_co2n2")')
        ok, _ = await run(pg)
        await tab(pg, 'expvalidation')
        await pg.set_input_files('#expFileInput', os.path.join(ROOT, 'test-fixtures', 'exp-good-seconds.csv'))
        await pg.wait_for_timeout(2000)
        ev = await pg.evaluate('document.getElementById("expValidationContent").innerText.length')
        st = await pg.evaluate('document.getElementById("expDataStatus").innerText')
        check(ev > 100, f"validation upload: status '{st.strip()[:60]}', tab {ev} chars")
        await pg.screenshot(path=os.path.join(OUTDIR, 'validation.png'))

        # NIST Cp check, isotherm preview
        await pg.evaluate('checkCpGasVsNist()')
        await pg.wait_for_timeout(800)
        cp = await pg.evaluate('document.getElementById("cpGasCheckResult").innerText')
        check(cp.startswith('NIST:'), f"NIST Cp check: {cp[:60]}")
        await pg.evaluate("v5Go('inputs'); v5View('all')")
        await pg.wait_for_timeout(300)
        await pg.evaluate('v5IsoPreview()')
        await pg.wait_for_timeout(500)
        check(await drawn(pg, 'chartIsoPrev') == 'ok', "isotherm preview drawn")
        await pg.evaluate("v5View('guided')")

        # every MTC mode and both momentum equations run
        for mode in ('constant', 'film', 'micropore', 'combined', 'macropore'):
            await pg.evaluate(f'setMTCMode("{mode}", document.querySelector(".mtc-tab[onclick*=\\"{mode}\\"]"))')
            await pg.evaluate('document.getElementById("t_run").value = "6000"; document.getElementById("N_grid").value = "20"')
            ok, dt = await run(pg)
            got = await pg.evaluate('!!(simData && simData.out && simData.meta.mtcMode)')
            m = await pg.evaluate('simData && simData.meta.mtcMode')
            check(ok and got and m == mode, f"MTC {mode}: run {dt:.1f}s")
        for eq in ('darcy', 'ergun'):
            await pg.evaluate(f'setDpEquation("{eq}")')
            ok, dt = await run(pg)
            con = await pg.evaluate('simData && simData.meta.solver.constrained')
            check(ok and con == (eq == 'ergun'), f"momentum {eq}: run {dt:.1f}s, constrained={con}")

        # pre-flight blocks a bad input; nothing sent
        n_before = len(await pg.evaluate('window.BT_WEB.logLines'))
        await pg.evaluate('document.getElementById("epsilon").value = "1.5"')
        await pg.evaluate('runSimulation()')
        await pg.wait_for_timeout(800)
        n_after = len(await pg.evaluate('window.BT_WEB.logLines'))
        check(n_after == n_before, "pre-flight blocks an out-of-range input (no engine call)")
        await pg.evaluate('document.getElementById("epsilon").value = "0.37"')

        # tour, theme, how-to
        await pg.evaluate('startTour()'); await pg.wait_for_timeout(600)
        tour = await pg.evaluate('!document.getElementById("v5Tour").hidden && document.getElementById("v5TourPop").innerText.length')
        for _ in range(3):
            await pg.evaluate('v5TourGo(1)'); await pg.wait_for_timeout(200)
        await pg.evaluate('endTour()'); await pg.wait_for_timeout(300)
        gone = await pg.evaluate('document.getElementById("v5Tour").hidden')
        check(tour > 20 and gone, f"tour starts, steps and ends (popover {tour} chars)")
        await pg.evaluate('toggleTheme()'); await pg.wait_for_timeout(400)
        dark = await pg.evaluate('document.documentElement.getAttribute("data-theme") || document.body.className')
        await pg.evaluate("v5Go('results')"); await pg.wait_for_timeout(400)
        await pg.screenshot(path=os.path.join(OUTDIR, 'results_dark.png'))
        await pg.evaluate("v5Go('inputs')"); await pg.wait_for_timeout(400)
        await pg.screenshot(path=os.path.join(OUTDIR, 'inputs_dark.png'))
        check('dark' in str(dark).lower(), f"theme toggles ({dark})")
        await pg.evaluate("v5Tab('howto')"); await pg.wait_for_timeout(800)
        h = await pg.evaluate('(() => { const d = document.getElementById("v5Help"); return d && !d.hidden ? [d.innerText.length, d.querySelectorAll(".katex").length] : [0, 0]; })()')
        await pg.screenshot(path=os.path.join(OUTDIR, 'howto.png'))
        await pg.evaluate('v5Help(false)')
        check(h[0] > 2000 and h[1] > 0, f"How-to guide opens ({h[0]} chars, {h[1]} KaTeX formulas rendered offline)")

        check(not errs, f"no page or console errors ({errs[:3]})")
        check(not blocked, f"offline: no request outside the page's origin ({blocked[:3]})")
        await b.close()

try:
    asyncio.run(main())
finally:
    srv.terminate()
print(f"screenshots and downloads: {OUTDIR}")
print(f"W6 functional sweep: {'PASS' if not fails else 'FAIL'} ({len(fails)} failing)")
sys.exit(0 if not fails else 1)
