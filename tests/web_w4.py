"""W4 gate: the browser build in a real browser (Playwright, Chromium), served from dist-web/ over http.

  1. page loads with no console error; the in-browser engine announces itself in the log;
  2. a run of the default case: result shown, solver = C engine, and the payload the page received is identical to the
     one Node builds from the same body (same wasm, same JS) - so W1-W3's gates carry over to the page;
  3. Stop during a long run: the run is cancelled within 2 s, and the next run still works;
  4. /api/ answers: an invalid body gives the server's 400 text; cp_gas = bt_engine.cp_gas_mixture (rel 1e-12);
     savecase downloads the case file; serverlog returns the engine's lines;
  5. no update-check prompt in the browser build.
Run: python tools/build_web.py && python tests/web_w4.py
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
sys.path.insert(0, ROOT)
import bt_engine as be
from playwright.async_api import async_playwright

fails = []


def check(ok, msg):
    print(("PASS " if ok else "FAIL ") + msg, flush=True)
    if not ok:
        fails.append(msg)


def free_port():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p


PORT = free_port()
srv = subprocess.Popen([sys.executable, '-m', 'http.server', str(PORT), '--bind', '127.0.0.1', '-d',
                        os.path.join(ROOT, 'dist-web')], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(1.0)
NODE_SIM = os.path.join(HERE, 'wasm', 'w3_results.mjs')


async def wait_idle(pg, limit=120):
    for _ in range(limit * 4):
        if await pg.evaluate('document.getElementById("runBtn").style.display') != 'none':
            return True
        await pg.wait_for_timeout(250)
    return False


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        ctx = await b.new_context(viewport={'width': 1366, 'height': 900}, accept_downloads=True)
        pg = await ctx.new_page()
        errs = []
        pg.on('console', lambda m: errs.append(m.text) if m.type == 'error' else None)
        pg.on('pageerror', lambda e: errs.append(str(e)))
        await pg.goto(f'http://127.0.0.1:{PORT}/index.html')
        await pg.wait_for_timeout(2500)
        lines = await pg.evaluate('window.BT_WEB.logLines')
        check(not errs and any('WebAssembly' in l for l in lines), f"1. loads cleanly, engine banner in the log ({len(errs)} console errors)")
        consent = await pg.evaluate('!document.getElementById("updConsent") || document.getElementById("updConsent").hidden')
        check(consent, "5. no update-check prompt in the browser build")

        body = json.loads(await pg.evaluate('JSON.stringify(gatherSimParams())'))
        await pg.evaluate('runSimulation()')
        check(await wait_idle(pg), "2. default run finishes")
        sim = json.loads(await pg.evaluate('JSON.stringify(simData)'))
        check(sim['meta']['solver']['engine'] == 'C', "2. solver is the C engine")
        tmp = tempfile.mkdtemp()
        json.dump([body], open(os.path.join(tmp, 'in.json'), 'w'))
        subprocess.run(['node', NODE_SIM, os.path.join(tmp, 'in.json'), os.path.join(tmp, 'out.json')], check=True)
        node = json.load(open(os.path.join(tmp, 'out.json')))[0]['payload']
        for d in (sim, node):
            d['meta']['solver']['attempts'][0]['seconds'] = 0
        check(json.dumps(sim, sort_keys=True) == json.dumps(node, sort_keys=True),
              f"2. page payload identical to the Node build of the same body ({len(sim['out']['time'])} points)")

        await pg.evaluate('document.getElementById("t_run").value = "1000000"; document.getElementById("N_grid").value = "100"')
        await pg.evaluate('runSimulation()')
        await pg.wait_for_timeout(1500)
        t0 = time.time()
        await pg.evaluate('document.getElementById("cancelBtn").click()')
        stopped = await wait_idle(pg, 5)
        check(stopped and time.time() - t0 < 2.0, f"3. Stop cancels a running solve ({time.time() - t0:.2f} s)")
        status = await pg.evaluate('document.getElementById("stText") ? document.getElementById("stText").textContent : ""')
        await pg.evaluate('document.getElementById("t_run").value = "3000"; document.getElementById("N_grid").value = "20"')
        await pg.evaluate('runSimulation()')
        check(await wait_idle(pg) and await pg.evaluate('!!(simData && simData.out)'), "3. the next run after Stop works")

        bad = await pg.evaluate('''fetch("/api/simulate", {method: "POST", body: JSON.stringify({gas1: "He", gas2: "He"})})
                                   .then(async r => [r.status, (await r.json()).detail])''')
        check(bad == [400, "Invalid input: gas1 and gas2 are both 'He'; this is a two-component simulation"],
              f"4. invalid body -> {bad[0]} with the server's text")
        cp = await pg.evaluate('''fetch("/api/cp_gas", {method: "POST", body: JSON.stringify({y_Feed: 0.25, T_Feed_C: 22, gas1: "CO2", gas2: "N2"})})
                                  .then(r => r.json())''')
        ref = float(be.cp_gas_mixture(0.25, 'CO2', 'N2', 22 + 273.15))
        check(abs(cp['Cp_gas'] - ref) <= 1e-12 * ref, f"4. cp_gas {cp['Cp_gas']:.10g} vs Python {ref:.10g}")
        async with pg.expect_download() as dl:
            res = await pg.evaluate('''fetch("/api/savecase", {method: "POST", body: JSON.stringify({name: "my case 1", report: {a: 1}})})
                                       .then(r => r.json())''')
        d = await dl.value
        check(d.suggested_filename == 'my_case_1.json' and res['name'] == 'my_case_1.json', f"4. savecase downloads {d.suggested_filename}")
        log = await pg.evaluate('fetch("/api/serverlog?lines=600").then(r => r.json())')
        check(log['available'] and any('sim ended' in l for l in log['lines']), f"4. serverlog has {len(log['lines'])} engine lines")
        await pg.screenshot(path=os.path.join(tmp, 'w4.png'))
        check(not errs, f"no console errors during the session ({errs[:3]})")
        await b.close()

try:
    asyncio.run(main())
finally:
    srv.terminate()
print(f"W4 browser build: {'PASS' if not fails else 'FAIL'}")
sys.exit(0 if not fails else 1)
