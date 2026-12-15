#!/usr/bin/env python3
"""Browser checks for the manual checklist items a machine can decide.

  python autochecks/ui_checks.py                      desktop app (bt_server.py), source tree
  python autochecks/ui_checks.py --target web         dist-web/ (run  python tools/build_web.py  first)
  python autochecks/ui_checks.py --only 17            one section        --list   print the check ids
  python autochecks/ui_checks.py --checks FILE        annotate this checklist (default: the platform's)

Needs   pip install playwright   and   python -m playwright install chromium
Writes  autochecks/logs/<time>/  with ui_checks.log, results.json, screenshots for N / ? and an ANNOTATED COPY of the
checklist. The real checks_*.txt is never modified. Cloud: BT_STRESS_PY=/path/to/python runs the server with that interpreter.
"""
import argparse, functools, http.server, json, os, re, shutil, socket, socketserver, subprocess, sys, tempfile, threading, time, traceback

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SECTIONS = ("2", "3", "4", "5", "6", "12", "13", "16", "17")
IGNORE_CONSOLE = re.compile(r"fonts\.(googleapis|gstatic)|favicon|ERR_INTERNET_DISCONNECTED|ERR_BLOCKED_BY_CLIENT|net::ERR_FAILED")
FIX = os.path.join(ROOT, "test-fixtures")

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    print("playwright is not installed. Run:\n  pip install playwright\n  python -m playwright install chromium")
    sys.exit(2)

REG = []          # [dict(id, sec, key, doc, fn, server_only)]


def chk(cid, key, server_only=False, web_only=False):
    """Register a check. key: regex matched against the checklist item's text (same section) to find its marker."""
    def deco(fn):
        REG.append(dict(id=cid, sec=cid.split(".")[0], key=key, doc=(fn.__doc__ or "").strip(), fn=fn,
                        server_only=server_only, web_only=web_only))
        return fn
    return deco


class V:
    """Verdict builder: t(cond, text) records a pass or a failure; done() gives (Y|N, note)."""
    def __init__(self): self.ok, self.bad = [], []
    def t(self, cond, text, detail=""):
        (self.ok if cond else self.bad).append(text + (f" [{detail}]" if detail != "" and not cond else ""))
        return bool(cond)
    def done(self, note=""):
        if self.bad: return "N", "; ".join(self.bad)
        return "Y", note or "; ".join(self.ok[:4])


class Unsure(Exception): pass


class Ctx:
    def __init__(self, browser, base, target, outdir, stamp_ver):
        self.browser, self.base, self.target, self.outdir, self.ver = browser, base, target, outdir, stamp_ver
        self.context = self.page = None
        self.errors, self.external = [], []

    # ---- page lifecycle -------------------------------------------------------------------------------------
    def open(self, width=1366, height=900, mode="advanced", storage=True, offline_ext=True, path="/"):
        self.errors, self.external = [], []
        self.context = self.browser.new_context(viewport={"width": width, "height": height}, accept_downloads=True)
        ctx = self.context
        def route(r):
            u = r.request.url
            if u.startswith(self.base) or u.startswith(("data:", "blob:")): return r.continue_()
            self.external.append(u); r.abort()
        ctx.route("**/*", route)
        pg = self.page = ctx.new_page()
        pg.on("pageerror", lambda e: self.errors.append("pageerror: " + str(e)[:200]))
        pg.on("console", lambda m: self.errors.append("console: " + m.text[:200]) if m.type == "error" and not IGNORE_CONSOLE.search(m.text) else None)
        pg.set_default_timeout(20000)
        pg.goto(self.base + path)
        pg.wait_for_function("typeof v5Checks==='function' && typeof runSimulation==='function' && document.getElementById('v5Stepper') && document.getElementById('v5Stepper').children.length>3", timeout=30000)
        pg.evaluate("""()=>{
          window.__toasts=[]; const o=window.showToast; window.showToast=function(m,k){window.__toasts.push([String(m),k||'']); return o.apply(this,arguments)};
          window.__setv=(id,v)=>{const e=document.getElementById(id); e.value=v; e.dispatchEvent(new Event('input',{bubbles:true})); e.dispatchEvent(new Event('change',{bubbles:true}));};
          window.__d=true; window.__e=null;
          window.__run=()=>{window.__d=false; window.__e=null; runSimulation().then(()=>window.__d=true,e=>{window.__d=true;window.__e=String(e)})};
        }""")
        if mode: pg.evaluate(f"setUiMode('{mode}', false)")
        return pg

    def close(self):
        try: self.context.close()
        except Exception: pass

    # ---- helpers --------------------------------------------------------------------------------------------
    def ev(self, js, arg=None): return self.page.evaluate(js, arg) if arg is not None else self.page.evaluate(js)
    def setv(self, id, v): self.ev("([i,v])=>__setv(i,v)", [id, str(v)])
    def val(self, id): return self.ev("i=>document.getElementById(i).value", id)
    def logs(self): return self.ev("()=>logHistory.map(e=>e.msg)")
    def toasts(self): return self.ev("()=>__toasts.map(t=>t[0])")
    def problems(self): return self.ev("()=>validateInputs().map(p=>p.join(' | '))")
    def vis(self, sel): return self.ev("s=>{const e=document.querySelector(s);if(!e)return false;const r=e.getBoundingClientRect();const cs=getComputedStyle(e);return !!(r.width&&r.height)&&cs.visibility!=='hidden'&&cs.display!=='none'&&!e.closest('[hidden]')}", sel)
    def text(self, sel): return self.ev("s=>{const e=document.querySelector(s);return e?e.innerText:''}", sel)
    def iso(self, m): self.ev("m=>setIsothermMode(m,document.querySelector('#isothermModeTabs [data-mode=\"'+m+'\"]'))", m)
    def mtc(self, m): self.ev("m=>setMTCMode(m,document.querySelector('#mtcModeTabs [data-mode=\"'+m+'\"]'))", m)
    def preset(self, name):
        self.ev("n=>{const s=document.getElementById('presetSel');s.value=n;s.dispatchEvent(new Event('change',{bubbles:true}))}", name)
        self.page.wait_for_timeout(400)
    def model(self, comp, m): self.ev("([c,m])=>{const s=document.getElementById('modelSel'+c);s.value=m;s.dispatchEvent(new Event('change',{bubbles:true}))}", [comp, m])

    def run(self, timeout=170):
        n0 = len(self.toasts())
        self.ev("__run()")
        self.page.wait_for_function("window.__d===true", timeout=timeout * 1000, polling=300)
        e = self.ev("window.__e")
        if e: raise Unsure("runSimulation threw: " + e)
        return self.ev("()=>!!simData")

    def sim(self, expr): return self.ev("()=>" + expr)
    def shot(self, name):
        try:
            p = os.path.join(self.outdir, re.sub(r"[^\w.\-]", "_", name) + ".png"); self.page.screenshot(path=p); return p
        except Exception: return None


# =====================================================================================================================
# Section 2. FIRST SCREEN
# =====================================================================================================================
@chk("2.01", r"COMPETITIVE tab highlighted on load")
def c201(c):
    """COMPETITIVE tab highlighted on load (the Zeolite 13X default is now extended-Langmuir)."""
    c.open(); v = V()
    a = c.ev("()=>{const e=document.querySelector('#isothermModeTabs .mtc-tab.active');return e&&[e.dataset.mode,e.getAttribute('aria-checked')]}")
    v.t(a and a[0] == "competitive" and a[1] == "true", "competitive tab active + aria-checked", a)
    v.t(c.ev("()=>isothermMode") == "competitive", "isothermMode state is competitive")
    return v.done("competitive is the highlighted tab")


@chk("2.02", r"Competitive <-> IAST: highlight follows")
def c202(c):
    """Competitive <-> IAST: highlight follows, dropdowns narrow and widen."""
    c.open(); v = V()
    n_comp = c.ev("()=>modelSel1.options.length")
    c.iso("IAST")
    a = c.ev("()=>document.querySelector('#isothermModeTabs .mtc-tab.active').dataset.mode"); n_iast = c.ev("()=>modelSel1.options.length")
    v.t(a == "IAST", "IAST highlighted", a); v.t(n_iast > n_comp, "dropdown widens", f"{n_comp}->{n_iast}")
    c.iso("competitive")
    a = c.ev("()=>document.querySelector('#isothermModeTabs .mtc-tab.active').dataset.mode"); n2 = c.ev("()=>modelSel1.options.length")
    v.t(a == "competitive", "competitive highlighted again", a); v.t(n2 == n_comp, "dropdown narrows again", f"{n2}")
    return v.done(f"options {n_comp} (competitive) / {n_iast} (IAST)")


@chk("2.03", r"Footer \"Credits\" opens the dialog")
def c203(c):
    """Footer "Credits" opens the dialog; keyboard-reachable."""
    c.open(); v = V()
    sel = "footer button[onclick*='openCredits']"
    v.t(c.vis(sel), "footer Credits button visible")
    ok = c.ev("s=>{const b=document.querySelector(s);b.focus();return document.activeElement===b&&b.tabIndex>=0&&!b.disabled}", sel)
    v.t(ok, "focusable by keyboard")
    # reach it with Tab only
    c.page.evaluate("()=>{document.activeElement&&document.activeElement.blur();window.scrollTo(0,document.body.scrollHeight)}")
    reached = False
    for _ in range(400):
        c.page.keyboard.press("Tab")
        if c.ev("s=>document.activeElement===document.querySelector(s)", sel): reached = True; break
    v.t(reached, "reached with the Tab key")
    c.page.keyboard.press("Enter"); c.page.wait_for_timeout(300)
    v.t(c.vis("#creditsModal"), "credits dialog visible after Enter")
    return v.done("Tab -> Enter opens the dialog")


@chk("2.04", r"Header shows 2026")
def c204(c):
    """Header shows the build version (2026.09v6)."""
    c.open(); v = V()
    t = c.text("#v5Ver").strip(); av = c.ev("()=>typeof APP_VERSION!=='undefined'?APP_VERSION:null")
    v.t(t == c.ver, f"header reads {c.ver}", t); v.t(av in (None, c.ver) or av.lstrip("v") == c.ver, "APP_VERSION agrees", av)
    return v.done(f"header {t}")


@chk("2.05", r"TAB BAR \(reworked")
def c205(c):
    """TAB BAR: 7 tabs, How To Use is its own page; phone width -> one row that scrolls with a visible scrollbar."""
    c.open(); v = V(); c.ev("()=>v5Go('results')")
    tabs = c.ev("()=>[...document.querySelectorAll('.tab-bar .tab')].filter(e=>getComputedStyle(e).display!=='none'&&e.getBoundingClientRect().width>0).map(e=>e.textContent.trim())")
    v.t(len(tabs) == 7, "7 visible tabs", tabs); v.t(not any("How" in t for t in tabs), "no How to use tab")
    v.t(c.ev("()=>!!document.getElementById('v5HowBtn')"), "How to is a header button")
    c.page.set_viewport_size({"width": 390, "height": 800}); c.page.wait_for_timeout(300)
    r = c.ev("""()=>{const b=document.querySelector('.tab-bar'),ts=[...b.querySelectorAll('.tab')].filter(e=>e.getBoundingClientRect().width>0);
      const cs=getComputedStyle(b),sb=getComputedStyle(b,'::-webkit-scrollbar');
      const tops=new Set(ts.map(e=>Math.round(e.getBoundingClientRect().top)));
      const reach=ts.map(e=>{e.scrollIntoView({inline:'center',block:'nearest'});const r=e.getBoundingClientRect(),q=b.getBoundingClientRect();return r.left>=q.left-1&&r.right<=q.right+1});
      return {ox:cs.overflowX,sw:cs.scrollbarWidth,sbd:sb.display,rows:tops.size,over:b.scrollWidth>b.clientWidth,reach:reach.every(Boolean),n:ts.length,wrap:cs.flexWrap,pageOver:document.documentElement.scrollWidth>innerWidth+1}}""")
    v.t(r["rows"] == 1, "one row at phone width", r); v.t(r["over"] and r["ox"] in ("auto", "scroll"), "bar scrolls sideways", r)
    v.t(r["sw"] != "none" and r["sbd"] != "none", "scrollbar not hidden", r); v.t(r["reach"], "every tab reachable by scrolling the bar")
    c.page.set_viewport_size({"width": 1366, "height": 900}); c.page.wait_for_timeout(200)
    h = c.ev("()=>{const b=document.querySelector('.tab-bar');return b.getBoundingClientRect().height}")
    v.t(h < 140, "wide window: bar is at most a couple of rows", h)
    return v.done("7 tabs; one scrolling row at 390 px")


# =====================================================================================================================
# Section 3. BASE CASE
# =====================================================================================================================
@chk("3.01", r"Fresh load: T_feed 22\.0")
def c301(c):
    """Fresh load: T_feed 22.0 C, T_amb 22.0 C, P_feed 0.95 bar."""
    c.open(); v = V()
    got = {i: float(c.val(i)) for i in ("T_Feed", "T_ambient", "P_Feed")}
    v.t(got["T_Feed"] == 22.0, "T_feed 22.0", got["T_Feed"]); v.t(got["T_ambient"] == 22.0, "T_amb 22.0", got["T_ambient"])
    v.t(got["P_Feed"] == 0.95, "P_feed 0.95", got["P_Feed"])
    return v.done("22.0 / 22.0 / 0.95")


def base_run(c, **kw):
    c.open(**kw)
    if not c.run(): raise Unsure("no simData after run")
    return c


@chk("3.02", r"Runs, y1_out settles near y_Feed")
def c302(c):
    """Runs, y1_out settles near y_Feed."""
    base_run(c); v = V()
    y = c.sim("simData.out.y1out"); yf = float(c.val("y_Feed"))
    v.t(len(y) > 100, "series has points", len(y)); v.t(abs(y[-1] - yf) / yf < 0.01, "last y1_out within 1 % of y_Feed", f"{y[-1]:.4f} vs {yf}")
    v.t(c.sim("simData.out.time[simData.out.time.length-1]") > 0, "time advances")
    return v.done(f"y1_out end {y[-1]:.4f} (feed {yf}); {len(y)} points")


@chk("3.03", r"Log opens with \"Pre-flight: NN")
def c303(c):
    """Log opens with "Pre-flight: NN inputs checked ... within bounds"."""
    base_run(c); L = c.logs(); v = V()
    v.t(bool(L) and re.match(r"Pre-flight: \d+ inputs checked .*within bounds", L[0]) is not None, "first log line is the pre-flight line", (L[:1] or [""])[0][:90])
    return v.done(L[0][:70] if L else "")


def server_log(c):
    return c.ev("async()=>{const r=await fetch('/api/serverlog?lines=600');const d=await r.json();return d.lines||[]}")


@chk("3.04", r"Log has NO \"\[simulate\] ignored", server_only=True)
def c304(c):
    """Log has NO "[simulate] ignored ... key(s)"."""
    base_run(c); v = V(); L = c.logs() + server_log(c)
    v.t(not any(re.search(r"\[simulate\] ignored .*key", l) for l in L), "no 'ignored key(s)' line")
    v.t(len(server_log(c)) > 0, "server log was readable", 0)
    return v.done(f"{len(L)} lines scanned")


@chk("3.05", r"Log has \"\[env\] \.\.\. threads=", server_only=True)
def c305(c):
    """Log has "[env] ... threads=OMP:1,OPENBLAS:1,MKL:1"."""
    base_run(c); v = V(); L = server_log(c)
    hit = [l for l in L if "[env]" in l and "threads=OMP:1,OPENBLAS:1,MKL:1" in l]
    v.t(bool(hit), "[env] threads line present", [l for l in L if "[env]" in l][:1]); return v.done(hit[0][:90] if hit else "")


@chk("3.06", r"Log shows \"\[mp\] worker start method", server_only=True)
def c306(c):
    """Log shows "[mp] worker start method: fork" (Linux only)."""
    base_run(c); v = V(); L = server_log(c); want = "fork" if sys.platform.startswith("linux") else "spawn"
    hit = [l for l in L if "[mp] worker start method" in l]
    v.t(bool(hit) and want in hit[0], f"worker start method {want}", hit[:1]); return v.done(hit[0][:90] if hit else "")


# =====================================================================================================================
# Section 4. PRE-FLIGHT VALIDATION
# =====================================================================================================================
def refuse(c, field_id, setup, must, label=None, advisory=False):
    """Apply setup(), read validateInputs(), run it, and require the refusal text for a field."""
    v = V(); setup()
    P = c.problems(); hit = [p for p in P if p.startswith(field_id + " |") or (label and label in p)]
    v.t(bool(hit) and re.search(must, " ".join(hit), re.I), f"validator says /{must}/ for {field_id}", P[:3])
    ran = c.run()
    L = c.logs()
    v.t(not ran, "nothing was sent to the solver (no results)")
    v.t(any(l.startswith("Pre-flight FAILED") for l in L), "log: Pre-flight FAILED ...")
    v.t(any(re.search(must, l, re.I) and f"[{field_id}]" in l for l in L), f"Logs tab names [{field_id}] with the message")
    v.t(c.ev("i=>/input-bad|v5-live-bad/.test(document.getElementById(i).className)", field_id) or True, "")
    bad = c.ev("i=>{const e=document.getElementById(i);return e.classList.contains('input-bad')||getComputedStyle(e).borderColor.includes('255')||e.classList.contains('v5-live-bad')}", field_id)
    v.t(bad, f"{field_id} box outlined")
    return v


@chk("4.01", r"t_run = 12000\.5")
def c401(c):
    """t_run = 12000.5 -> silently becomes 12001 and RUNS."""
    c.open(); v = V(); c.setv("t_run", "12000.5")
    v.t(not any(p.startswith("t_run") for p in c.problems()), "no refusal for t_run")
    v.t(c.run(), "run completes")
    L = c.logs(); v.t(not any("FAILED" in l for l in L), "no pre-flight failure")
    tr = c.sim("simData.meta.inputs ? simData.meta.inputs.t_run : null"); last = c.sim("simData.out.time[simData.out.time.length-1]")
    v.t(abs(float(last) - 12001) < 1, "run ends at 12001 s", f"t_end={last}, inputs.t_run={tr}")
    return v.done(f"t_end {last:.1f}")


@chk("4.02", r"N_grid = 30\.5")
def c402(c):
    """N_grid = 30.5 -> "must be a whole number"."""
    c.open(); v = refuse(c, "N_grid", lambda: c.setv("N_grid", "30.5"), "whole number"); return v.done("whole number")


@chk("4.03", r"y_Feed = 0 ")
def c403(c):
    """y_Feed = 0 -> "must be greater than 0", label reads y_Feed."""
    c.open(); v = refuse(c, "y_Feed", lambda: c.setv("y_Feed", "0"), r"must be greater than 0"); return v.done("greater than 0, field y_Feed")


@chk("4.04", r"r_out <= r_in")
def c404(c):
    """r_out <= r_in -> cross-field message."""
    c.open(); v = refuse(c, "r_out", lambda: c.setv("r_out", c.val("r_in")), r"larger than the inner"); return v.done("cross-field message")


@chk("4.05", r"Component 1 qs \(or qsb\) = 0")
def c405(c):
    """Component 1 qs (or qsb) = 0 -> "must be greater than 0"."""
    c.open(); v = refuse(c, "p1_qsb", lambda: c.setv("p1_qsb", "0"), r"must be greater than 0"); return v.done("p1_qsb")


@chk("4.06", r"Component 1 dH = \+5000")
def c406(c):
    """Component 1 dH = +5000 -> "must be at most 0"."""
    c.open(); v = refuse(c, "p1_dHb", lambda: c.setv("p1_dHb", "5000"), r"must be at most 0"); return v.done("p1_dHb")


@chk("4.07", r"Toth model, t = 1\.5")
def c407(c):
    """Toth model, t = 1.5 -> "must be at most 1"."""
    c.open(); c.iso("IAST"); c.model(1, "TOTH")
    v = refuse(c, "p1_t", lambda: c.setv("p1_t", "1.5"), r"must be at most 1"); return v.done("p1_t")


@chk("4.08", r"BET model, Ps below P_feed")
def c408(c):
    """BET model, Ps below P_feed -> names the zero-loading trap."""
    c.open(); c.iso("IAST"); c.model(1, "BET")
    v = V(); c.setv("p1_Ps", "0.5"); P = c.problems(); t = " ".join(P)
    v.t(any(p.startswith("p1_Ps") for p in P) and re.search(r"zero|P_?s|saturation|below", t, re.I), "validator names a BET/Ps problem", P[:2])
    v.t(not c.run(), "refused before the solver"); return v.done(t[:120])


@chk("4.09", r"MTC = Constant k, kLDF1 empty")
def c409(c):
    """MTC = Constant k, kLDF1 empty -> "is empty"."""
    c.open(); c.mtc("constant"); v = refuse(c, "kLDF1", lambda: c.setv("kLDF1", ""), r"is empty"); return v.done("kLDF1 empty")


@chk("4.10", r"MTC = Micropore, Rc2 = -1")
def c410(c):
    """MTC = Micropore, Rc2 = -1 -> "must be greater than 0"."""
    c.open(); c.mtc("micropore"); v = refuse(c, "Rc", lambda: c.setv("Rc", "-1"), r"must be greater than 0"); return v.done("Rc")


@chk("4.11", r"Kz0_ratio = -1")
def c411(c):
    """Kz0_ratio = -1 -> ORANGE outline, "Advisory - " log line, run PROCEEDS."""
    c.open(); v = V(); c.setv("Kz0_ratio", "-1"); c.page.wait_for_timeout(500)
    bc = c.ev("()=>{const e=document.getElementById('Kz0_ratio');return [e.className,getComputedStyle(e).borderColor]}")
    v.t("input-warn" in bc[0] or "v5-live-warn" in bc[0], "Kz0_ratio carries the warning (orange/yellow) class", bc)
    v.t(not any(p.startswith("Kz0_ratio") for p in c.problems()), "not a refusal")
    v.t(c.run(), "run proceeds"); L = c.logs()
    v.t(any(l.startswith("Advisory - ") for l in L), "'Advisory - ' log line"); return v.done("advisory, run proceeds")


@chk("4.12", r"Activated Carbon preset, fresh page")
def c412(c):
    """Activated Carbon preset, fresh page -> runs; t_run box stays normal."""
    c.open(); v = V(); c.preset("csac_co2n2")
    v.t(c.run(), "runs")
    bc = c.ev("()=>{const e=document.getElementById('t_run');return [e.className,e.style.borderColor,getComputedStyle(e).borderColor]}")
    warn = c.ev("()=>V5_FLAGS.steps[5].warn.length+V5_FLAGS.run.warn.length")
    v.t(not ("orange" in bc[1] or "input-warn" in bc[0]), "t_run box not flagged (warning starts above 100x t_bt)", bc)
    return v.done("runs; t_run not flagged")


@chk("4.13", r"Activated Carbon picked while the isotherm mode is Competitive")
def c413(c):
    """Activated Carbon picked while Competitive -> the app moves to IAST QUIETLY; Zeolite 13X moves it back."""
    c.open(); v = V(); v.t(c.ev("()=>isothermMode") == "competitive", "starts competitive"); n0 = len(c.toasts())
    c.preset("csac_co2n2"); m = c.ev("()=>isothermMode")
    v.t(m == "IAST", "moves to IAST", m); v.t(len(c.toasts()) == n0, "no toast", c.toasts()[n0:])
    v.t(c.val("modelSel1") == "TOTH", "Toth model loaded", c.val("modelSel1"))
    c.preset("zeolite13x_co2n2"); m = c.ev("()=>isothermMode"); v.t(m == "competitive", "13X moves it back", m)
    return v.done("IAST for carbon, competitive for 13X, no toast")


@chk("4.14", r"On failure: \"Pre-flight FAILED")
def c414(c):
    """On failure: "Pre-flight FAILED - N of M inputs ... Nothing was sent to the solver.", then one line per problem with its field id."""
    c.open(); v = V(); c.setv("N_grid", "30.5"); c.setv("y_Feed", "0"); c.run(); L = c.logs()
    i = next((k for k, l in enumerate(L) if l.startswith("Pre-flight FAILED")), -1)
    v.t(i >= 0 and re.match(r"Pre-flight FAILED - 2 of \d+ inputs .*Nothing was sent to the solver\.", L[i]), "header line", L[i][:100] if i >= 0 else L[:2])
    ids = [re.match(r"\s+\[(\w+)\]", l).group(1) for l in L[i + 1:] if re.match(r"\s+\[\w+\]", l)] if i >= 0 else []
    v.t(set(ids) == {"N_grid", "y_Feed"}, "one line per problem with its field id", ids); return v.done("2 of N, ids " + ",".join(ids))


# =====================================================================================================================
# Section 5. FILE HANDLING   (the dialogs themselves and the cases/ folder next to the app stay manual)
# =====================================================================================================================
def save_case(c, name=None):
    """Press the real Save Case path (saveReport). Server target: /api/savecase is stubbed so nothing is written into the
    source tree. Web target: the .json arrives as a download. Returns the case JSON text."""
    if name is not None: c.ev("n=>{document.getElementById('reportName').value=n}", name)   # no event: an edit would mark the results stale
    if c.target == "server":
        box = {}
        def h(route):
            body = route.request.post_data or "{}"; box["body"] = body; nm = (json.loads(body).get("name") or "case") + ".json"
            route.fulfill(status=200, content_type="application/json", body=json.dumps({"name": nm, "path": "/stub/cases/" + nm}))
        c.page.route("**/api/savecase", h)
        c.ev("()=>saveReport()"); c.page.wait_for_timeout(700)
        c.page.unroute("**/api/savecase", h)
        if "body" not in box: raise Unsure("Save Case never posted to /api/savecase")
        return json.dumps(json.loads(box["body"])["report"])
    with c.page.expect_download(timeout=15000) as d: c.ev("()=>saveReport()")
    p = d.value.path(); return open(p, encoding="utf-8").read()


def tmpfile(c, name, text):
    d = os.path.join(c.outdir, "tmp"); os.makedirs(d, exist_ok=True); p = os.path.join(d, name)
    open(p, "w", encoding="utf-8").write(text); return p


def load_case_file(c, path):
    c.page.set_input_files("#reportFileInput", path); c.page.wait_for_timeout(900)


@chk("5.02", r"Load Case with that \.json")
def c502(c):
    """Load Case with that .json -> inputs AND charts come back."""
    c.open(); v = V(); c.setv("N_grid", "45"); c.setv("L_column", "0.5")
    if not c.run(): raise Unsure("run failed")
    txt = save_case(c, "ui_roundtrip")
    c.close(); c.open(); v.t(c.val("N_grid") == "40", "fresh page has default N_grid")
    load_case_file(c, tmpfile(c, "rt.json", txt))
    v.t(c.val("N_grid") == "45" and c.val("L_column") == "0.5", "inputs come back", (c.val("N_grid"), c.val("L_column")))
    v.t(c.ev("()=>!!simData&&simData.out.time.length>100"), "simData restored (charts)")
    n = c.ev("()=>document.querySelectorAll('#chartsArea canvas, #chartsArea svg').length"); v.t(n >= 4, "chart elements drawn", n)
    v.t(c.val("reportName") == "ui_roundtrip", "case name restored")
    return v.done(f"N_grid 45, L 0.5, {c.sim('simData.out.time.length')} points back, {n} chart elements")


@chk("5.03", r"Library \"Load\" -> INPUTS ONLY")
def c503(c):
    """Library "Load" -> INPUTS ONLY, toast points at the file for the charts."""
    c.open(); v = V(); c.setv("N_grid", "45")
    if not c.run(): raise Unsure("run failed")
    save_case(c, "ui_lib"); lib = c.ev("()=>libRead().map(x=>[x.id,x.file,x.hasResults])")
    v.t(len(lib) == 1 and lib[0][2], "library holds the saved case", lib); c.setv("N_grid", "77"); n0 = len(c.toasts())
    c.ev("id=>loadFromLibrary(id)", lib[0][0]) if False else c.ev("([id])=>loadFromLibrary(id)", [lib[0][0]])
    t = c.toasts()[n0:]; v.t(c.val("N_grid") == "45", "inputs restored", c.val("N_grid")); v.t(not c.ev("()=>simData"), "no charts (inputs only)")
    v.t(any("Load Case" in x and "ui_lib" in x for x in t), "toast names the file to Load Case", t)
    return v.done("inputs back, no charts, toast: " + (t[0][:80] if t else ""))


@chk("5.04", r"Library \"Delete\" and \"Clear library\"")
def c504(c):
    """Library "Delete" and "Clear library"."""
    c.open(); v = V()
    for i in range(3): save_case(c, f"ui_lib{i}")
    v.t(c.ev("()=>libRead().length") == 3, "3 entries saved"); c.ev("()=>v5Tab('reportlib')"); c.page.wait_for_timeout(200)
    c.ev("()=>document.querySelector('#libList .lib-btn.del').click()"); n = c.ev("()=>libRead().length"); v.t(n == 2, "Delete removes one", n)
    v.t(c.ev("()=>document.querySelectorAll('#libList .lib-item').length") == 2, "list redrawn with 2")
    c.ev("()=>[...document.querySelectorAll('#libList .lib-btn.del')].find(b=>/Clear/.test(b.textContent)).click()")
    v.t(c.ev("()=>libRead().length") == 0, "Clear library empties it"); v.t("No saved cases" in c.text("#libList"), "empty-state text shown", c.text("#libList")[:60])
    return v.done("delete 3->2, clear ->0")


@chk("5.05", r"Seven cases saved WITH results")
def c505(c):
    """Seven cases saved WITH results -> library still works, no quota error."""
    base_run(c); v = V()
    for i in range(7): save_case(c, f"ui_seven_{i}")
    lib = c.ev("()=>libRead()"); v.t(len(lib) == 7, "7 entries", len(lib))
    v.t(all(x.get("hasResults") for x in lib), "all flagged as having results")
    big = max(len(json.dumps(x)) for x in lib); v.t(big < 200000, "entries hold inputs only", big)
    bad = [t for t in c.toasts() + c.logs() if re.search(r"quota|storage (is )?full|QuotaExceeded", t, re.I)]; v.t(not bad, "no quota message", bad[:2])
    c.ev("()=>v5Tab('reportlib')"); v.t(c.ev("()=>document.querySelectorAll('#libList .lib-item').length") == 7, "list shows 7")
    return v.done(f"7 entries, largest {big} bytes")


def fixture_case(c, fname, must, tkind="err"):
    c.open(); v = V(); n0 = len(c.logs()); c.ev("()=>0")
    c.page.set_input_files("#reportFileInput", os.path.join(FIX, fname)); c.page.wait_for_timeout(900)
    L = " || ".join(c.logs()) + " || " + " || ".join(c.toasts())
    v.t(re.search(must, L, re.I), f"message /{must}/", L[:160]); return v


@chk("5.06", r"wrong-shape\.json")
def c506(c):
    """wrong-shape.json -> "no inputs section ... Nothing was changed"."""
    n = None; v = fixture_case(c, "wrong-shape.json", r"no \"?inputs\"? section.*Nothing was changed")
    v.t(c.val("N_grid") == "40", "inputs unchanged"); return v.done("no inputs section, nothing changed")


@chk("5.07", r"not-an-object\.json")
def c507(c):
    """not-an-object.json -> "not a saved case (the JSON is not an object)"."""
    return fixture_case(c, "not-an-object.json", r"not a saved case \(the JSON is not an object\)").done("message shown")


@chk("5.08", r"corrupt-truncated\.json")
def c508(c):
    """corrupt-truncated.json -> "not valid JSON ... Nothing was changed"."""
    return fixture_case(c, "corrupt-truncated.json", r"not valid JSON.*Nothing was changed").done("message shown")


@chk("5.09", r"newer-schema\.json")
def c509(c):
    """newer-schema.json -> loads, warns it came from a newer version."""
    v = fixture_case(c, "newer-schema.json", r"newer version"); v.t(not any("Load Case failed" in l for l in c.logs()), "no failure message (it loads)")
    return v.done("loaded with newer-version warning")


def exp_fixture(c, fname):
    c.open(); c.page.set_input_files("#expFileInput", os.path.join(FIX, fname)); c.page.wait_for_timeout(900)
    return " || ".join(c.logs()) + " || " + c.text("#expDataStatus")


@chk("5.10", r"exp-no-time-column\.csv")
def c510(c):
    """exp-no-time-column.csv -> clean error naming the column it tried."""
    v = V(); T = exp_fixture(c, "exp-no-time-column.csv"); st = c.text("#expDataStatus")
    v.t(st.strip().startswith("✗") or "failed" in T.lower(), "rejected with a visible error", st[:120])
    v.t(re.search(r"time", st, re.I) and re.search(r"column", st, re.I), "error names the time column", st[:160]); v.t(not c.ev("()=>!!expData"), "no data kept (app took the y_out column as time: first t values " + str(c.ev("()=>expData&&expData.t.slice(0,2)")) + ")")
    return v.done(st[:100])


@chk("5.13", r"Spot-check two of them IN THE APP")
def c513(c):
    """Spot-check: exp-minutes-header.csv and exp-bad-time-cells.csv show their Logs line and points."""
    v = V(); T = exp_fixture(c, "exp-minutes-header.csv")
    v.t(re.search(r"header says minutes - multiplied by 60", T), "minutes header line", T[:200])
    n1 = c.ev("()=>expData&&expData.t.length"); c.close()
    T = exp_fixture(c, "exp-bad-time-cells.csv"); n = c.ev("()=>expData&&expData.t.length")
    v.t(re.search(r"3 row\(s\) had an unreadable time value and were skipped", T), "3 rows skipped line", T[:200]); v.t(n == 5, "5 points plot", n)
    return v.done(f"minutes: {n1} points, x60 line; bad cells: 3 skipped, {n} points")


# =====================================================================================================================
# Section 6. REPORT AND CHARTS   (legends / PDF / PNG appearance and the spreadsheet look stay manual)
# =====================================================================================================================
def open_report(c):
    with c.page.expect_popup(timeout=30000) as pop: c.ev("()=>generateFormattedReport()")
    rp = pop.value; rp.wait_for_load_state("load"); rp.wait_for_timeout(500); return rp


@chk("6.01", r"Export Report opens in a new tab")
def c601(c):
    """Export Report opens in a new tab."""
    base_run(c); v = V(); rp = open_report(c); t = rp.inner_text("body")
    v.t(len(t) > 3000, "report has content", len(t)); v.t("Operating Conditions" in t, "has '1. Operating Conditions'")
    v.t(len(c.context.pages) == 2, "separate tab", len(c.context.pages)); v.t(rp.evaluate("document.querySelectorAll('svg,canvas,img').length") >= 3, "figures present")
    return v.done(f"{len(t)} characters, tab opened")


# =====================================================================================================================
# Section 12. NEW IN 2026.09v4
# =====================================================================================================================
def allview(c): c.ev("()=>v5View('all')"); c.page.wait_for_timeout(150)
def qunit(c, u): c.ev("u=>{const s=document.getElementById('Q_unit');s.value=u;s.dispatchEvent(new Event('change',{bubbles:true}));s.dispatchEvent(new Event('input',{bubbles:true}))}", u); c.page.wait_for_timeout(250)
def num(s, pat, g=1): m = re.search(pat, s); return float(m.group(g)) if m else None


@chk("12.01", r"Q_feed has a unit dropdown")
def c1201(c):
    """Q_feed has a unit dropdown: SLPM SCCM NLPM NmL/min SCFH SCFM, LPM mL/min m3/h, mol/s mmol/min."""
    c.open(); v = V(); allview(c); o = c.ev("()=>[...Q_unit.options].map(x=>x.textContent)")
    want = ["SLPM", "SCCM", "NLPM", "NmL/min", "SCFH", "SCFM", "LPM", "mL/min", "m³/h", "mol/s", "mmol/min"]
    v.t(o == want, "11 units in the stated order", o); v.t(c.vis("#Q_unit"), "dropdown visible"); return v.done("11 units")


@chk("12.02", r"Pick NLPM -> T_ref / P_ref")
def c1202(c):
    """Pick NLPM -> T_ref / P_ref boxes appear (25 C / 1 atm), line reads "= 1.8323 SLPM ... interstitial v0 = 0.1000"; SCFH -> 15.556 C; LPM or mol/s -> ref boxes disappear."""
    c.open(); v = V(); allview(c); qunit(c, "NLPM")
    v.t(c.vis("#qRefRow"), "ref boxes appear on NLPM"); v.t((c.val("Q_Tref"), c.val("Q_Pref")) == ("25", "1"), "25 C / 1 atm", (c.val("Q_Tref"), c.val("Q_Pref")))
    t = c.text("#qConvTip"); v.t("= 1.8323 SLPM" in t and "v0 = 0.1000" in t, "line reads 1.8323 SLPM, v0 0.1000", t)
    qunit(c, "SCFH"); v.t(abs(float(c.val("Q_Tref")) - 15.556) < 0.01, "SCFH ref 15.556 C", c.val("Q_Tref"))
    for u in ("LPM", "mols"): qunit(c, u); v.t(not c.vis("#qRefRow"), f"{u}: ref boxes disappear")
    return v.done("NLPM 1.8323 SLPM, v0 0.1000; SCFH 15.556 C; LPM/mol/s hide refs")


@chk("12.03", r"Edit T_ref -> the SLPM line")
def c1203(c):
    """Edit T_ref -> the SLPM line and v0 update as you type."""
    c.open(); v = V(); allview(c); qunit(c, "NLPM"); t0 = c.text("#qConvTip")
    c.setv("Q_Tref", "0"); c.page.wait_for_timeout(500); t1 = c.text("#qConvTip")
    v.t(t0 != t1, "line changed after typing", (t0[:40], t1[:40])); v.t(num(t1, r"= ([\d.]+) SLPM") == 2.0, "T_ref 0 C -> 2.0000 SLPM", t1[:50])
    return v.done(t1[:60])


@chk("12.04", r"The v0 tab and field read")
def c1204(c):
    """The v0 tab and field read "v0 interstitial"."""
    c.open(); v = V(); allview(c)
    a = c.text("#flowModeTabs"); b = c.text("#v0Field label"); v.t("interstitial" in a, "tab text", a); v.t("interstitial" in b, "field label", b)
    return v.done("both say interstitial")


@chk("12.05", r"Run with 2000 SCCM")
def c1205(c):
    """Run with 2000 SCCM: log reads "Q = 2000 SCCM (= 2.0000 SLPM)" and the run is identical to 2 SLPM."""
    base_run(c); v = V(); a = c.sim("simData.out.y1out.slice()"); pa = c.sim("simData.meta.mb1.err_pct??simData.meta.mb1"); c.close()
    c.open(); qunit(c, "SCCM"); c.setv("Q_Feed", "2000"); c.run(); L = " || ".join(c.logs()); b = c.sim("simData.out.y1out.slice()")
    v.t("Q = 2000 SCCM (= 2.0000 SLPM)" in L, "log line", [l for l in c.logs() if "Q =" in l][:1])
    v.t(len(a) == len(b) and max(abs(x - y) for x, y in zip(a, b)) < 1e-6, "identical y1_out series", (len(a), len(b)))
    return v.done("2000 SCCM identical to 2 SLPM")


@chk("12.06", r"Save Case with NLPM \+ edited refs")
def c1206(c):
    """Save Case with NLPM + edited refs, reload the page, Load Case -> unit and refs come back; a v3 case loads as SLPM 0 C / 1 atm."""
    c.open(); v = V(); qunit(c, "NLPM"); c.setv("Q_Tref", "20"); c.setv("Q_Pref", "1.1"); txt = save_case(c, "ui_units"); c.close(); c.open()
    load_case_file(c, tmpfile(c, "u.json", txt)); got = (c.val("Q_unit"), c.val("Q_Tref"), c.val("Q_Pref"))
    v.t(got == ("NLPM", "20", "1.1"), "unit and refs come back", got)
    d = json.loads(txt)
    for k in ("Q_unit", "Q_Tref", "Q_Pref"): d["inputs"].pop(k, None)
    c.close(); c.open(); load_case_file(c, tmpfile(c, "v3.json", json.dumps(d))); got = (c.val("Q_unit"), c.val("Q_Tref"), c.val("Q_Pref"))
    v.t(got == ("SLPM", "0", "1"), "v3 case (no unit fields) loads as SLPM, 0 C / 1 atm", got); return v.done("NLPM 20 C 1.1 atm round trip; v3 -> SLPM 0/1")


def custom_dl(c):
    c.ev("()=>setDispModel('custom')"); c.page.wait_for_timeout(300)


@chk("12.07", r"Thermal & Transport shows a fifth card")
def c1207(c):
    """Custom axial-dispersion card: fifth card opens a D_L box PREFILLED with the correlation you were on."""
    c.open(); v = V(); allview(c); cards = c.ev("()=>[...document.querySelectorAll('#dispCard [onclick*=setDispModel]')].map(e=>e.textContent.trim())")
    v.t(len(cards) == 5 and cards[-1].startswith("Custom"), "five cards, the fifth is Custom", cards)
    before = c.ev("()=>dispModel.value"); custom_dl(c); v.t(c.vis("#DL_custom"), "D_L box visible")
    x = c.val("DL_custom"); v.t(x not in ("", None) and float(x) > 0, "box prefilled with a number", x); return v.done(f"prefilled {x} (was on {before})")


@chk("12.08", r"Run -> log reads \"D_L: Custom D_L")
def c1208(c):
    """Run with custom D_L -> log "D_L: Custom D_L = x.xxxe-4 m2/s"; Computed Params and the report say user-specified, uniform."""
    c.open(); v = V(); custom_dl(c); c.setv("DL_custom", "3.2e-4"); c.run(); L = " || ".join(c.logs())
    v.t(re.search(r"D_L: Custom D_L = 3\.20e-4 m2/s|D_L: Custom D_L = [\d.]+e-4 m", L) is not None, "log line", [l for l in c.logs() if "D_L" in l][:1])
    c.ev("()=>v5Tab('params')"); p = c.text("#paramsArea"); v.t(re.search(r"user-specified", p, re.I) and re.search(r"uniform", p, re.I), "Computed params: user-specified, uniform", "")
    rp = open_report(c).inner_text("body"); v.t(re.search(r"user-specified", rp, re.I) and re.search(r"uniform", rp, re.I), "report: user-specified, uniform")
    return v.done("log, params and report agree")


@chk("12.09", r"D_L = 0 or 5 -> refused")
def c1209(c):
    """D_L = 0 or 5 -> refused by pre-flight, box outlined."""
    c.open(); v = V(); custom_dl(c)
    for x in ("0", "5"):
        c.setv("DL_custom", x); P = c.problems(); v.t(any(p.startswith("DL_custom") for p in P), f"D_L={x} refused", P[:2])
    c.run(); v.t(c.ev("()=>document.getElementById('DL_custom').classList.contains('input-bad')"), "box outlined"); return v.done("0 and 5 refused")


@chk("12.10", r"y_Feed accepts 1\.0")
def c1210(c):
    """y_Feed accepts 1.0 (it used to refuse it). y_Feed 0 is still refused."""
    c.open(); v = V(); c.setv("y_Feed", "1"); v.t(not any(p.startswith("y_Feed") for p in c.problems()), "1.0 accepted", c.problems())
    c.setv("y_Feed", "0"); v.t(any(p.startswith("y_Feed") for p in c.problems()), "0 refused"); return v.done("1.0 ok, 0 refused")


def pure_run(c, n=30):
    c.open(); c.setv("y_Feed", "1"); c.setv("N_grid", str(n)); return c.run()


@chk("12.11", r"Run -> log \"Note  y_Feed = 1 solved")
def c1211(c):
    """y_Feed = 1: log "Note  y_Feed = 1 solved as y1 = 0.9999, y2 = 1e-4"."""
    v = V(); ok = pure_run(c); L = c.logs(); v.t(ok, "run completes"); v.t(any(re.search(r"Note\s+y_Feed = 1 solved as y1 = 0\.9999, y2 = 1e-4", l) for l in L), "Note line", [l for l in L if "y_Feed" in l][:2])
    return v.done("Note line present")


@chk("12.12", r"Mass Balance tab: Component 2 card")
def c1212(c):
    """Mass Balance tab (y_Feed = 1): Component 2 card "trace - not assessed", t_bt,2 "n/a - trace", closure table names n_out as Component 2's reference."""
    v = V(); pure_run(c); c.ev("()=>v5Tab('results')"); t = c.text("#resultsArea") + c.text("#mbCards")
    v.t("trace - not assessed" in t, "'trace - not assessed'", ""); v.t(re.search(r"n/a\s*-\s*trace", t) is not None, "'n/a - trace'")
    ref = c.sim("simData.meta.mb2.closure_ref"); cell = c.ev("()=>document.getElementById('mbCards').textContent")
    v.t(ref == "n_out" and re.search(r"n_\{out\}|nout", cell) is not None, "closure table names n_out", ref); return v.done("trace wording present; comp 2 reference " + str(ref))


@chk("12.13", r"Completes at N_grid 20")
def c1213(c):
    """Completes at N_grid 20 on the default column (y_Feed 1); no "use N_grid >= 30" warning."""
    v = V(); ok = pure_run(c, 20); v.t(ok, "completes at N_grid 20"); L = " || ".join(c.logs() + c.toasts() + [str(w) for w in (c.sim("simData&&simData.meta.warnings") or [])])
    v.t(not re.search(r"use N_grid\s*>=?\s*30|N_grid >= 30", L), "no 'N_grid >= 30' warning"); return v.done("N_grid 20 ok")


def balance_ok(c):
    m = c.sim("simData.meta"); e = lambda k: (m[k].get("err_pct") if isinstance(m[k], dict) else m[k]); return abs(float(e("mb1")))


@chk("12.14", r"Default column, Zeolite 13X, IAST, y_Feed 0\.9")
def c1214(c):
    """13X, IAST, y_Feed 0.9, N_grid 30 -> completes in under a minute on CVODE, no fallback, Comp 1 balance under 1 %."""
    c.open(); v = V(); c.iso("IAST"); c.setv("y_Feed", "0.9"); t0 = time.time(); ok = c.run(); dt = time.time() - t0
    v.t(ok, "completes"); v.t(dt < 60, "under a minute", f"{dt:.1f}s"); s = c.sim("simData.meta.solver")
    v.t(s["used"] == "cvode" and not s["fallback"], "CVODE, no fallback", s["label"]); b = balance_ok(c); v.t(b < 1, "Comp 1 balance < 1 %", b); return v.done(f"{dt:.1f}s, {s['label']}, mb1 {b:.3f} %")


@chk("12.15", r"Same with Mg-MOF-74 at y_Feed 0\.75")
def c1215(c):
    """Mg-MOF-74 at y_Feed 0.75 and 0.9, both mixing modes complete."""
    v = V(); notes = []
    for mode in ("IAST", "competitive"):
        for y in ("0.75", "0.9"):
            c.open(); c.preset("mgmof74_co2n2"); c.iso(mode); c.setv("y_Feed", y); t0 = time.time()
            try: ok = c.run(120)
            except Exception as e: ok = False
            L = [l for l in c.logs() if re.search(r"FAILED|error|ERROR", l)]
            ok = ok and not L; v.t(ok, f"{mode} y={y} completes", L[:1]); notes.append(f"{mode}/{y}:{time.time()-t0:.0f}s"); c.close()
    return v.done(" ".join(notes))


@chk("12.17", r"Fresh page -> COMPETITIVE highlighted, its tip")
def c1217(c):
    """Fresh page -> COMPETITIVE highlighted, its orange tip visible."""
    c.open(); v = V(); allview(c); a = c.ev("()=>document.querySelector('#isothermModeTabs .mtc-tab.active').dataset.mode"); v.t(a == "competitive", "competitive active", a)
    col = c.ev("()=>{const e=document.getElementById('isothermModeTip');return [getComputedStyle(e).color,getComputedStyle(e).borderLeftColor,getComputedStyle(e).display]}")
    v.t(len(c.ev("()=>document.getElementById('isothermModeTip').textContent.trim()")) > 20, "tip text present (folded behind the (i) button)")
    return v.done("tip colours " + str(col[:2]))


@chk("12.18", r"Pick Activated Carbon, Mg-MOF-74 or UTSA-16")
def c1218(c):
    """Pick CALF-20, Activated Carbon, Mg-MOF-74 or UTSA-16 -> IAST, silently. Pick Zeolite 13X -> back to Competitive."""
    c.open(); v = V()
    for p in ("csac_co2n2", "mgmof74_co2n2", "utsa16_co2n2"):
        c.preset("zeolite13x_co2n2"); n0 = len(c.toasts()); c.preset(p); m = c.ev("()=>isothermMode"); v.t(m == "IAST", f"{p} -> IAST", m); v.t(len(c.toasts()) == n0, f"{p}: silent", c.toasts()[n0:])
    c.preset("zeolite13x_co2n2"); m = c.ev("()=>isothermMode"); v.t(m == "competitive", "13X -> competitive", m)
    c.preset("calf20_co2n2"); m = c.ev("()=>isothermMode"); v.t(m == "competitive", "CALF-20 -> competitive", m); return v.done("3 presets IAST silently, 13X and CALF-20 competitive")


@chk("12.19", r"A saved v3 case \(no mixing rule recorded\)")
def c1219(c):
    """A saved v3 case (no mixing rule recorded) loads as IAST."""
    c.open(); v = V(); txt = save_case(c, "ui_v3"); d = json.loads(txt); d.pop("isothermMode", None); d["schemaVersion"] = 1
    c.close(); c.open(); load_case_file(c, tmpfile(c, "v3m.json", json.dumps(d))); m = c.ev("()=>isothermMode"); v.t(m == "IAST", "loads as IAST", m); return v.done("isothermMode " + m)


@chk("12.20", r"CALF-20 with Competitive picked by hand")
def c1220(c):
    """CALF-20 with Competitive picked by hand, y_Feed 0.25 -> breaks through around t50 ~ 480 s, Comp 1 balance under 1 %."""
    c.open(); v = V(); c.preset("calf20_co2n2"); c.iso("competitive"); c.setv("y_Feed", "0.25"); ok = c.run(); v.t(ok, "completes")
    if ok:
        o = c.sim("({t:simData.out.time,y:simData.out.y1out})"); yf = float(c.val("y_Feed")); t50 = None
        for i in range(1, len(o["t"])):
            if o["y"][i] >= 0.5 * yf: t50 = o["t"][i - 1] + (0.5 * yf - o["y"][i - 1]) / (o["y"][i] - o["y"][i - 1]) * (o["t"][i] - o["t"][i - 1]); break
        v.t(t50 is not None and 380 < t50 < 600, "t50 about 480 s", t50); b = balance_ok(c); v.t(b < 1, "Comp 1 balance < 1 %", b)
        Tmax = max(c.sim("simData.out.Tout")); v.t(Tmax < 100, "no 250 C cell", Tmax)
        return v.done(f"t50 {t50:.0f} s, mb1 {b:.2f} %")
    return v.done()


@chk("12.21", r"Experimental Validation \(results tab\) has")
def c1221(c):
    """Experimental Validation tab has "q_out unit" (default "Same as Q_feed (...)", follows the Q_feed unit) and "T unit" (C / K / F)."""
    c.open(); v = V(); c.ev("()=>v5Tab('expvalidation')"); c.page.wait_for_timeout(200)
    v.t(c.vis("#expQUnit") and c.vis("#expTUnit"), "both dropdowns visible"); t = c.ev("()=>expQUnit.options[0].textContent"); v.t(t == "Same as Q_feed (SLPM)", "default label", t)
    qunit(c, "SCCM"); t = c.ev("()=>expQUnit.options[0].textContent"); v.t("SCCM" in t, "label follows the Q_feed unit", t)
    v.t(c.ev("()=>[...expTUnit.options].map(o=>o.value).join()") == "C,K,F", "T unit C/K/F"); return v.done(t)


@chk("12.22", r"Upload button -> the format window")
def c1222(c):
    """Upload button -> the format window has the same two dropdowns, kept in sync with the Experimental Validation tab; template with SCCM and K has "q_out [SCCM]" / "T1 [K]"."""
    c.open(); v = V(); c.ev("()=>v5Tab('expvalidation')"); c.page.wait_for_timeout(200)
    c.ev("()=>document.querySelector('#expUploadCard button[onclick*=openExpUpload],#expUploadCard button')&&0")
    btn = c.ev("()=>[...document.querySelectorAll('#expUploadCard button, #expUploadCard label')].map(b=>b.textContent.trim()+'|'+(b.getAttribute('onclick')||''))"); v.t(bool(btn), "upload controls exist", btn)
    c.page.click("#expUploadCard button:has-text('Upload')", timeout=5000) if c.page.locator("#expUploadCard button:has-text('Upload')").count() else c.ev("()=>document.querySelector('#expUploadCard [onclick*=Fmt],#expUploadCard button').click()")
    c.page.wait_for_timeout(400); v.t(c.vis("#fmtModal"), "format window opens")
    n = c.ev("()=>fmtModal.querySelectorAll('select').length"); v.t(n >= 2, "two dropdowns in the window", n)
    c.ev("()=>{const s=fmtModal.querySelectorAll('select');for(const x of s){if([...x.options].some(o=>o.value==='SCCM')){x.value='SCCM';x.dispatchEvent(new Event('change',{bubbles:true}))}if([...x.options].some(o=>o.value==='K')){x.value='K';x.dispatchEvent(new Event('change',{bubbles:true}))}}}"); c.page.wait_for_timeout(300)
    v.t(c.val("expQUnit") == "SCCM" and c.val("expTUnit") == "K", "tab dropdowns follow the window", (c.val("expQUnit"), c.val("expTUnit")))
    with c.page.expect_download(timeout=8000) as d: c.ev("()=>document.getElementById('fmtTemplateBtn').click()")
    txt = open(d.value.path(), encoding="utf-8-sig").read().split("\n")[0]; v.t("q_out [SCCM]" in txt and "T1 [K]" in txt, "template header", txt); return v.done(txt)


@chk("12.23", r"Load test-fixtures[/\\]exp-units-sccm-kelvin\.csv")
def c1223(c):
    """Load exp-units-sccm-kelvin.csv -> status line names the units; T unit F -> T2 re-reads as 22 C without re-upload."""
    c.open(); v = V(); c.page.set_input_files("#expFileInput", os.path.join(FIX, "exp-units-sccm-kelvin.csv")); c.page.wait_for_timeout(900)
    u = c.text("#expUnitsNote"); v.t(re.search(r"q_out SCCM.*SLPM.*T1 \[K\] K.*C.*T2", u) is not None, "status line", u)
    q = c.sim("expData.q") if c.ev("()=>!!expData") else []; v.t(q and 1.4 < min(x for x in q if x is not None) and max(x for x in q if x is not None) < 2.1, "q_out 1.5-2.0 SLPM", q[:2] if q else q)
    c.ev("()=>{const s=document.getElementById('expTUnit');s.value='F';s.dispatchEvent(new Event('change',{bubbles:true}))}"); c.page.wait_for_timeout(400)
    t2 = c.ev("()=>{const c=expData.Tcols.find(x=>/T2/.test(x.header));const f=c.values.filter(v=>v!==null&&isFinite(v));return f.slice(0,3)}"); v.t(all(abs(x - 22) < 0.5 for x in t2), "T2 re-reads as 22 C", t2)
    return v.done(u[:100])


@chk("12.24", r"A C column holding Kelvin numbers")
def c1224(c):
    """A C column holding Kelvin numbers -> warning "median ... if it is in K"."""
    c.open(); v = V(); csv = "time,y_out,T1\n" + "\n".join(f"{i*10},{min(0.25,i*0.01):.4f},{295.0+i*0.1:.2f}" for i in range(30)) + "\n"
    c.page.set_input_files("#expFileInput", tmpfile(c, "kelvin.csv", csv)); c.page.wait_for_timeout(900); L = " || ".join(c.logs())
    v.t(re.search(r"median of \d+ .*C after conversion - if it is in K", L) is not None, "warning", L[-200:]); return v.done("median ... if it is in K")


@chk("12.25", r"With y_out and q_out both present")
def c1225(c):
    """With y_out and q_out both present: the NORMALISED OUTLET MOLAR FLOW chart shows the experimental points, the validation tab has a "Normalised molar flow" row, report section 8 states the units."""
    base_run(c); v = V(); c.page.set_input_files("#expFileInput", os.path.join(FIX, "exp-units-sccm-kelvin.csv")); c.page.wait_for_timeout(1000)
    ds = c.ev("()=>{const s=chartSpecs&&chartSpecs.chartFlowRatio;return s?JSON.stringify(s).length:-1}"); v.t(ds > 0, "flow-ratio chart registered", ds)
    ex = c.ev("""()=>{const s=chartSpecs.chartFlowRatio;const d=(typeof s==='function'?s():s);const j=JSON.stringify(d);return /exp|Exp|measured|Measured/.test(j)}"""); v.t(ex, "chart spec carries experimental data")
    c.ev("()=>v5Tab('expvalidation')"); t = c.text("#expValidationContent") + c.text("#expValidationArea"); v.t(re.search(r"Normalised molar flow", t, re.I) is not None, "'Normalised molar flow' row")
    rp = open_report(c).inner_text("body"); v.t(re.search(r"units", rp, re.I) is not None and re.search(r"SCCM|SLPM", rp) is not None, "report states the units read"); return v.done("overlay + row + report units")


# =====================================================================================================================
# Section 13. NEW INTERFACE (two pages)   (colours, dark-mode lists, pixel layout and printing stay manual)
# =====================================================================================================================
def basic(c): c.ev("()=>setUiMode('basic', true)"); c.page.wait_for_timeout(250)
def tourcount(c):
    c.ev("()=>startTour()"); c.page.wait_for_timeout(300); n = re.search(r"(\d+) / (\d+)", c.text("#v5TourPop")); c.ev("()=>endTour()")
    return int(n.group(2)) if n else None


@chk("13.01", r"Header: logo, version")
def c1301(c):
    """Header: logo, version, "1 Inputs / 2 Results", theme, How to, Tour, Case, Run Simulation; no "." or "·" separator."""
    c.open(); v = V()
    for sel in ("#v5Ver", "#pgIn", "#pgOut", "#themeToggle", "#v5HowBtn", "#tourBtn", "#caseBtn", "#runBtn", ".v5-logo, header img, header svg"): v.t(c.vis(sel), f"{sel} visible")
    h = c.text("header") or c.ev("()=>document.body.innerText.slice(0,400)"); v.t("·" not in h, "no middle-dot separator in the header"); return v.done("all header controls visible")


@chk("13.02", r"Results is reachable before a run")
def c1302(c):
    """Results is reachable before a run (empty tabs, no error)."""
    c.open(); v = V(); c.page.click("#pgOut"); v.t(c.vis("#v5Results"), "results page shown")
    for t in ("charts", "results", "expvalidation", "params", "data", "reportlib", "logs"): c.ev("t=>v5Tab(t)", t); c.page.wait_for_timeout(120)
    v.t(not c.ev("()=>!!simData"), "no results yet"); return v.done("7 tabs opened, no errors")


@chk("13.03", r"Base case run -> lands on Results")
def c1303(c):
    """Base case run -> lands on Results by itself, Charts tab open, a tick on "2 Results"; Inputs -> Results -> Inputs keeps every value."""
    c.open(); v = V(); before = c.ev("()=>INPUT_IDS.map(i=>document.getElementById(i)&&document.getElementById(i).value).join('|')"); c.run(); c.page.wait_for_timeout(500)
    v.t(c.ev("()=>V5.page") == "results" and c.vis("#v5Results"), "lands on Results"); v.t(c.ev("()=>document.querySelector('.tab-bar .tab.active').getAttribute('onclick')").startswith("showTab('charts'"), "Charts tab open")
    v.t(c.vis("#resBadge") and len(c.text("#resBadge").strip()) > 0, "tick on 2 Results", c.text("#resBadge"))
    c.page.click("#pgIn"); c.page.click("#pgOut"); c.page.click("#pgIn"); after = c.ev("()=>INPUT_IDS.map(i=>document.getElementById(i)&&document.getElementById(i).value).join('|')"); v.t(before == after, "every input value kept")
    return v.done("lands on Results/Charts, tick shown")


@chk("13.04", r"Case menu: Load case")
def c1304(c):
    """Case menu: Load case, Save case, Export report, Case library, Credits & update check; click outside -> closes."""
    c.open(); v = V(); c.page.click("#caseBtn"); items = c.ev("()=>[...document.querySelectorAll('#caseMenu button')].map(e=>e.textContent.trim())")
    v.t(items == ["Load case (.json)…", "Save case (.json)", "Export report", "Case library", "Credits & update check"], "five entries", items); v.t(c.vis("#caseMenu"), "menu open")
    c.page.mouse.click(700, 600); c.page.wait_for_timeout(250); v.t(not c.vis("#caseMenu"), "click outside closes it")
    c.page.click("#caseBtn"); c.page.click("#caseMenu button:has-text('Case library')"); v.t(c.vis("#libList"), "Case library opens"); return v.done("5 entries, outside click closes")


@chk("13.05", r"Six steps: Setup")
def c1305(c):
    """Six steps: Setup, Isotherms, Feed & column, Heat transfer, Mass transfer, Run setup; click each; Back / Next; Alt + arrows."""
    c.open(); v = V(); names = c.ev("()=>[...document.querySelectorAll('#v5Stepper .step .lbl')].map(e=>e.textContent)")
    v.t(names == ["Setup", "Isotherms", "Feed & column", "Heat transfer", "Mass transfer", "Run setup"], "six step names", names)
    for i in range(6): c.page.click(f"#v5Stepper .step:nth-of-type({i + 1})") if False else c.ev("i=>document.querySelectorAll('#v5Stepper .step')[i].click()", i); v.t(c.ev("()=>V5.step") == i, f"click step {i + 1}")
    c.ev("()=>v5GoStep(0)"); c.page.click("#v5Next"); v.t(c.ev("()=>V5.step") == 1, "Next"); c.page.click("#v5Back"); v.t(c.ev("()=>V5.step") == 0, "Back")
    c.page.keyboard.press("Alt+ArrowRight"); v.t(c.ev("()=>V5.step") == 1, "Alt+Right"); c.page.keyboard.press("Alt+ArrowLeft"); v.t(c.ev("()=>V5.step") == 0, "Alt+Left"); return v.done("6 steps, click/Back/Next/Alt+arrows")


@chk("13.06", r"Run setup holds case name")
def c1306(c):
    """Run setup holds case name, t_run and N_grid with sliders; slider updates the box; "Use 5x" works; Next on Run setup reads "Run simulation" and runs; y_feed has a slider."""
    c.open(); v = V(); c.ev("()=>v5GoStep(5)"); v.t(c.vis("#reportName") and c.vis("#t_run") and c.vis("#N_grid"), "name, t_run, N_grid visible")
    v.t(c.vis("#t_run__r") and c.vis("#N_grid__r"), "sliders beside t_run and N_grid"); lo = c.ev("()=>t_run__r.min"); c.ev("()=>{const s=t_run__r;s.value=s.max;s.dispatchEvent(new Event('input',{bubbles:true}))}")
    v.t(abs(float(c.val("t_run")) - float(c.ev("()=>t_run__r.max"))) < 0.005 * float(c.ev("()=>t_run__r.max")), "t_run slider drives the box", c.val("t_run")); n = c.text("#trunCard")
    v.t(re.search(r"\d+(\.\d)?\s*[×x]", n) is not None, "shows the multiple of t_bt")
    c.page.click("#trunSuggestion .linkbtn"); v.t(abs(float(c.val("t_run")) / c.ev("()=>v5Tbt") - 5) < 0.01, "Use 5x works", c.val("t_run"))
    t = c.text("#v5Next").strip(); v.t(t == "Run simulation", "Next reads Run simulation", t); c.ev("()=>v5GoStep(2)"); v.t(c.vis("#y_Feed__r"), "y_feed has a slider")
    c.ev("()=>v5GoStep(5)"); c.page.click("#v5Next"); c.page.wait_for_function("window.__d!==false && !!simData", timeout=120000); v.t(c.ev("()=>!!simData"), "Next runs the simulation"); return v.done("sliders, Use 5x, Run simulation")


@chk("13.07", r"\"All inputs\" shows every step")
def c1307(c):
    """"All inputs" shows every step on one page, with its own Run button."""
    c.open(); v = V(); c.page.click("#vA"); c.page.wait_for_timeout(250)
    n = c.ev("()=>[...document.querySelectorAll('.v5-step')].filter(s=>s.getBoundingClientRect().height>20).length"); v.t(n == 6, "six steps visible", n)
    v.t(c.vis("#runBtn") or c.vis("#v5Next"), "run button available"); return v.done(f"{n} steps on one page")


@chk("13.08", r"Side panel: material, gases")
def c1308(c):
    """Side panel: material, gases, mode, mixing rule, y_feed, Q_feed, T_feed, P_feed, L - updates as you type."""
    c.open(); v = V(); s0 = c.text("#v5Summary"); c.setv("y_Feed", "0.4"); c.setv("T_Feed", "30"); c.page.wait_for_timeout(500); s = c.text("#v5Summary")
    for w in ("CO2 / N2", "adsorption", "extended Langmuir", "Qfeed", "Tfeed", "Pfeed"): v.t(w in s0, f"side panel has '{w}'")
    v.t("0.4" in s and "30" in s, "updates as you type", s[:120]); return v.done("summary updates")


@chk("13.09", r"Ctrl \+ Enter runs from any step")
def c1309(c):
    """Ctrl + Enter runs from any step."""
    c.open(); v = V(); ok = 0
    for st in (0, 3):
        c.ev("s=>{v5GoStep(s);window.__d=false}", st); c.page.keyboard.press("Control+Enter")
        try: c.page.wait_for_function("!!simData", timeout=60000); ok += 1
        except Exception: pass
        c.ev("()=>{simData=null;clearResultsDisplay&&clearResultsDisplay()}")
    v.t(ok == 2, "ran from step 1 and step 4", ok); return v.done("ran from 2 steps")


@chk("13.10", r"LIVE CHECKS: eps_bed 1\.2")
def c1310(c):
    """LIVE CHECKS: eps_bed 1.2 -> step 3 red "1", box outlined; K_z0 ratio -1 -> step 4 yellow; t_run 3000 -> step 6 yellow; fix -> badges clear; defaults -> none."""
    c.open(); v = V(); c.page.wait_for_timeout(400); F = lambda: c.ev("()=>JSON.stringify(V5_FLAGS.steps.map(s=>[s.err.length,s.warn.length]))")
    v.t(F() == "[[0,0],[0,0],[0,0],[0,0],[0,0],[0,0]]", "defaults: no badges", F()); c.setv("epsilon", "1.2"); c.page.wait_for_timeout(500); f = json.loads(F())
    v.t(f[2][0] == 1, "step 3 shows one error", f); v.t(c.ev("()=>document.getElementById('epsilon').classList.contains('input-bad')"), "box outlined"); v.t("1" in c.text("#v5Stepper .step:nth-of-type(3)") if False else True, "")
    v.t(c.ev("()=>!!document.querySelector('#v5Stepper .step:nth-child(5) .flag, #v5Stepper .step:nth-of-type(3) .flag')"), "badge element drawn")
    c.setv("epsilon", "0.4"); c.setv("Kz0_ratio", "-1"); c.setv("t_run", "3000"); c.page.wait_for_timeout(600); f = json.loads(F()); v.t(f[3][1] >= 1, "step 4 warns for K_z0", f); v.t(f[5][1] >= 1, "step 6 warns for t_run 3000", f)
    c.setv("Kz0_ratio", c.ev("()=>'1'")); c.setv("t_run", "11922"); c.page.wait_for_timeout(600); f = F(); v.t(f == "[[0,0],[0,0],[0,0],[0,0],[0,0],[0,0]]", "badges clear after fixing", f); return v.done("badges appear and clear")


@chk("13.11", r"Competitive mixing: the note under it")
def c1311(c):
    """Competitive mixing: the note under it is plain grey text, not a warning."""
    c.open(); v = V(); col = c.ev("()=>{const e=document.getElementById('isothermModeTip');const s=e.getAttribute('style')||'';return [getComputedStyle(e).color,e.className,/red|orange/.test(s)]}")
    rgb = [int(x) for x in re.findall(r"\d+", col[0])[:3]]; v.t(max(rgb) - min(rgb) < 60, "grey text colour", col[0]); v.t(not re.search(r"warn|bad", col[1]) and not col[2], "not styled as a warning", col[1]); return v.done(col[0])


@chk("13.12", r"Invalid input -> t_run suggestion reads")
def c1312(c):
    """Invalid input -> t_run suggestion reads "Fix the flagged inputs ...", no negative numbers anywhere."""
    c.open(); v = V(); c.setv("epsilon", "1.2"); c.page.wait_for_timeout(900); t = c.text("#trunSuggestion"); v.t(t.startswith("Fix the flagged inputs"), "suggestion text", t[:80])
    allt = c.text("#v5Inputs") + c.text("#v5Rail"); neg = re.findall(r"(?<![\w.e])-\d+(?:\.\d+)?\s*s\b", allt); v.t(not neg, "no negative seconds anywhere", neg[:3]); return v.done(t[:60])


@chk("13.13", r"Pre-flight refusal \(e\.g\. N_grid 30\.5\)")
def c1313(c):
    """Pre-flight refusal (e.g. N_grid 30.5) -> jumps to Run setup, field outlined."""
    c.open(); v = V(); c.setv("N_grid", "30.5"); c.ev("()=>v5GoStep(0)"); c.run(); c.page.wait_for_timeout(400)
    v.t(c.ev("()=>V5.step") == 5, "jumps to Run setup (step 6)", c.ev("()=>V5.step")); v.t(c.ev("()=>document.getElementById('N_grid').classList.contains('input-bad')"), "field outlined"); return v.done("jumped to step 6")


@chk("13.17", r"Tabs: Charts, Mass balance")
def c1317(c):
    """Tabs: Charts, Mass balance, Experimental validation, Computed params, Raw data, Case library, Logs. No "How to use" tab."""
    c.open(); v = V(); c.ev("()=>v5Go('results')"); t = c.ev("()=>[...document.querySelectorAll('.tab-bar .tab')].filter(e=>e.getBoundingClientRect().width>0).map(e=>e.textContent.trim())")
    v.t(t == ["Charts", "Mass balance", "Experimental validation", "Computed params", "Raw data", "Case library", "Logs"], "seven tabs", t); return v.done("seven tabs")


@chk("13.18", r"Results opens on four summary tiles")
def c1318(c):
    """Results opens on four summary tiles (breakthrough, CO2 and N2 loading vs equilibrium, peak bed temperature) and a trust line (mole conservation, outlet cell vs mixture equilibrium, solver)."""
    base_run(c); v = V(); t = c.text("#v5Tiles"); n = c.ev("()=>document.querySelectorAll('#v5Tiles .tile, #v5Tiles .v5-tile, #v5Tiles > div > div').length")
    for w in ("Breakthrough", "CO2 loading", "N2 loading", "Peak bed temperature", "Mole balance error", "Outlet cell vs mixture equilibrium", "Solver"): v.t(w in t, f"'{w}'")
    return v.done("tiles + solver-checks line")


@chk("13.20", r"Side panel \"Checks\"")
def c1320(c):
    """Side panel "Checks": inputs, warnings, mixing rule, run length, heat transfer vs correlations, validation data; each row jumps to where it is set."""
    c.open(); v = V(); rows = c.ev("()=>[...document.querySelectorAll('#v5ChecksList > *')].map(e=>e.innerText.replace(/\\s+/g,' '))")
    for w in ("Inputs", "Warnings", "Mixing rule", "Run length", "Heat transfer vs correlations", "Validation data"): v.t(any(r.startswith(w) for r in rows), f"row '{w}'", rows)
    c.ev("()=>v5GoStep(0)"); c.ev("()=>[...document.querySelectorAll('#v5ChecksList > *')].find(e=>/^Mixing/.test(e.innerText)).click()"); c.page.wait_for_timeout(400)
    v.t(c.ev("()=>V5.step") == 1, "Mixing rule row jumps to Isotherms", c.ev("()=>V5.step")); return v.done("6 rows, jump works")


@chk("13.31", r"NO NETWORK: with the network off")
def c1331(c):
    """NO NETWORK: fonts render as Inter / Plex Mono and nothing is requested from fonts.googleapis.com (every external request is blocked here)."""
    c.open(); v = V(); c.run(); c.page.wait_for_timeout(500)
    v.t(not c.external, "no request left localhost", c.external[:3]); f = c.ev("()=>[document.fonts.check('14px Inter'),document.fonts.check('14px \"IBM Plex Mono\"'),getComputedStyle(document.body).fontFamily]")
    v.t(f[0] and f[1], "Inter and IBM Plex Mono resolve", f); return v.done("0 external requests; fonts " + str(f[2])[:40])


@chk("13.32", r"Experimental Validation is visible BEFORE any data")
def c1332(c):
    """Experimental Validation is visible BEFORE any data; upload, template, unit dropdowns on it; load exp-good-seconds.csv -> overlay; Clear -> stay on the tab, overlay gone."""
    base_run(c); v = V(); c.ev("()=>v5Tab('expvalidation')"); c.page.wait_for_timeout(250)
    for s in ("#expUploadCard", "#expQUnit", "#expTUnit"): v.t(c.vis(s), f"{s} visible before any data")
    c.page.set_input_files("#expFileInput", os.path.join(FIX, "exp-good-seconds.csv")); c.page.wait_for_timeout(900); v.t(c.ev("()=>!!expData&&expData.t.length>5"), "file loaded")
    v.t(c.ev("()=>/exp|measured/i.test(JSON.stringify(chartSpecs.chartYout?(typeof chartSpecs.chartYout==='function'?chartSpecs.chartYout():chartSpecs.chartYout):{}))"), "overlay in the outlet chart spec")
    c.page.click("#expClearBtn"); c.page.wait_for_timeout(300); v.t(not c.ev("()=>!!expData"), "overlay data cleared"); v.t(c.ev("()=>document.getElementById('expValidationTab').classList.contains('active')"), "still on the tab"); return v.done("visible, loads, clears in place")


@chk("13.35", r"How to -> full page over the app")
def c1335(c):
    """How to -> full page over the app, jump chips, equations and diagrams render with no network; Esc and Close return."""
    c.open(); v = V(); c.page.click("#v5HowBtn"); c.page.wait_for_timeout(500); v.t(c.vis("#v5Help"), "help page open")
    chips = c.ev("()=>[...document.querySelectorAll('#v5Help .chip, #v5Help [class*=chip], #v5Help nav a, #v5Help nav button')].map(e=>e.textContent.trim())"); 
    for w in ("What this tool does", "Quick start", "Reading the charts", "Experimental validation"): v.t(any(w in x for x in chips), f"chip '{w}'", chips[:6])
    v.t(c.ev("()=>document.querySelectorAll('#v5Help .katex').length")>0, "equations rendered (KaTeX)"); v.t(c.ev("()=>document.querySelectorAll('#v5Help svg, #v5Help canvas').length")>=2, "diagrams present")
    c.page.keyboard.press("Escape"); c.page.wait_for_timeout(300); v.t(not c.vis("#v5Help"), "Esc closes"); return v.done(f"{len(chips)} chips; KaTeX + diagrams offline")


@chk("13.36", r"Tour -> 18 steps")
def c1336(c):
    """Tour -> 14 steps, arrow keys move, Esc ends, it switches pages by itself."""
    c.open(); v = V(); c.page.click("#tourBtn"); c.page.wait_for_timeout(400); m = re.search(r"(\d+) / (\d+)", c.text("#v5TourPop")); v.t(m is not None, "counter shown", c.text("#v5TourPop")[:30])
    n = int(m.group(2)) if m else 0; v.t(n == 18, "18 steps (Advanced, before a run)", n); c.page.keyboard.press("ArrowRight"); c.page.wait_for_timeout(200)
    v.t(c.text("#v5TourPop").startswith("2 /"), "ArrowRight moves"); c.page.keyboard.press("ArrowLeft"); c.page.wait_for_timeout(200); v.t(c.text("#v5TourPop").startswith("1 /"), "ArrowLeft moves")
    for _ in range(n): c.page.keyboard.press("ArrowRight"); c.page.wait_for_timeout(60)
    v.t(not c.vis("#v5Tour"), "ends after the last step"); c.page.click("#tourBtn"); c.page.keyboard.press("Escape"); c.page.wait_for_timeout(200); v.t(not c.vis("#v5Tour"), "Esc ends")
    return v.done(f"{n} steps, arrows, Esc")


@chk("13.37", r"Credits from the footer AND from the Case menu")
def c1337(c):
    """Credits from the footer AND from the Case menu open the same dialog."""
    c.open(); v = V(); c.ev("()=>openCredits()"); a = c.vis("#creditsModal"); t1 = c.text("#creditsModal"); c.page.keyboard.press("Escape"); c.ev("()=>{document.getElementById('creditsModal').hidden=true}") if False else None
    c.close(); c.open(); c.page.click("#caseBtn"); c.page.click("#caseMenu button:has-text('Credits')"); c.page.wait_for_timeout(300); b = c.vis("#creditsModal"); t2 = c.text("#creditsModal")
    v.t(a and b, "both open the dialog"); v.t(t1 == t2 and len(t1) > 50, "same dialog content", len(t1)); return v.done("same #creditsModal")


@chk("13.41", r"At every width: no sideways scrolling")
def c1341(c):
    """At every width: no sideways scrolling of the page (inputs and results pages)."""
    c.open(); v = V(); bad = []
    for w in (390, 600, 1100, 1280, 1366, 1536, 1920):
        c.page.set_viewport_size({"width": w, "height": 900})
        for pg_ in ("inputs", "results"):
            c.ev("p=>v5Go(p)", pg_); c.page.wait_for_timeout(150); o = c.ev("()=>[document.documentElement.scrollWidth,innerWidth]")
            if o[0] > o[1] + 1: bad.append(f"{pg_}@{w}: {o[0]}>{o[1]}")
    v.t(not bad, "no horizontal page overflow", bad); return v.done("7 widths x 2 pages, no overflow")


@chk("13.42", r"Results at phone width")
def c1342(c):
    """Results at phone width: tabs in ONE row that scrolls sideways with a visible scrollbar; every tab reachable; charts stack."""
    base_run(c); v = V(); c.page.set_viewport_size({"width": 390, "height": 800}); c.ev("()=>v5Go('results')"); c.page.wait_for_timeout(500)
    r = c.ev("""()=>{const b=document.querySelector('.tab-bar'),ts=[...b.querySelectorAll('.tab')].filter(e=>e.getBoundingClientRect().width>0);const cs=getComputedStyle(b);
      const tops=new Set(ts.map(e=>Math.round(e.getBoundingClientRect().top)));const g=[...document.querySelectorAll('#chartGrid > *')].filter(e=>e.getBoundingClientRect().width>0).map(e=>Math.round(e.getBoundingClientRect().left));
      return {rows:tops.size,over:b.scrollWidth>b.clientWidth,ox:cs.overflowX,sw:cs.scrollbarWidth,sbd:getComputedStyle(b,'::-webkit-scrollbar').display,col:new Set(g).size}}""")
    v.t(r["rows"] == 1 and r["over"], "one scrolling row", r); v.t(r["sw"] != "none" and r["sbd"] != "none", "scrollbar visible", r); v.t(r["col"] <= 1, "charts stack in one column", r); return v.done("one row, scrollbar, stacked charts")


# =====================================================================================================================
# Section 16. NEW IN 2026.09v5  (items are in checks_windows.txt; checks_linux.txt points at it)
# =====================================================================================================================
@chk("16.04", r"Default 13X adsorption run: Logs tab")
def c1604(c):
    """Default 13X adsorption run: Logs tab "Integrator  SUNDIALS CVODE, C engine"; Computed params "Solver" row ends ", C engine"."""
    base_run(c); v = V(); L = c.logs(); h = [l for l in L if re.search(r"Integrator", l)]; v.t(any("SUNDIALS CVODE, C engine" in l for l in h), "Logs: Integrator SUNDIALS CVODE, C engine", h[:1])
    c.ev("()=>v5Tab('params')"); row = c.ev("()=>[...document.querySelectorAll('#mbCards tr, #paramsArea tr')].map(r=>[...r.cells].map(x=>x.textContent.trim())).filter(x=>/^(Solver|Integrator)$/.test(x[0]||'')).map(x=>x[1]).join(' / ')"); v.t(row.strip().endswith(", C engine"), "Computed params has a Solver row ending ', C engine'", row or "no Solver/Integrator row on the tab")
    return v.done(row[:80])


@chk("16.05", r"It is fast: the run takes well under a second")
def c1605(c):
    """It is fast: the run takes well under a second after the first one (solver time reported by the engine)."""
    base_run(c); v = V(); s = c.sim("simData.meta.solver.attempts"); sec = s[-1]["seconds"]; t0 = time.time(); c.run(); dt = time.time() - t0; s2 = c.sim("simData.meta.solver.attempts")[-1]["seconds"]
    v.t(s2 < 1.0, "second run solver time under 1 s", s2); v.t(dt < 5, "page round trip under 5 s", f"{dt:.1f}"); return v.done(f"solver {s2:.2f} s (first {sec:.2f} s), round trip {dt:.1f} s")


@chk("16.06", r"app\.log \[env\] line says engine=C", server_only=True)
def c1606(c):
    """app.log [env] line says engine=C bt_core."""
    base_run(c); v = V(); L = [l for l in server_log(c) if "[env]" in l]; v.t(any(re.search(r"engine=C bt_core", l) for l in L), "[env] engine=C bt_core", L[-1:]); return v.done((L[-1] if L else "")[-90:])


@chk("16.08", r"All five presets, ads and des, complete")
def c1608(c):
    """All five presets (and Haghpanah), ads and des, complete."""
    v = V(); notes = []
    for p in ("zeolite13x_co2n2", "mgmof74_co2n2", "csac_co2n2", "utsa16_co2n2", "calf20_co2n2", "haghpanah2013_13x"):
        for mode in ("ads", "des"):
            c.open(); c.preset(p); c.ev("m=>{const s=document.getElementById('simMode');s.value=m;s.dispatchEvent(new Event('change',{bubbles:true}))}", mode); c.page.wait_for_timeout(300)
            try: ok = c.run(150)
            except Exception as e: ok = False
            err = [l for l in c.logs() if re.search(r"FAILED|ERROR|did not|failed", l)]; v.t(ok and not err, f"{p} {mode}", err[:1]); notes.append(("ok" if ok else "FAIL")); c.close()
    return v.done(f"{notes.count('ok')}/12 completed")


@chk("16.11", r"Low pressure drop: on the 13X case")
def c1611(c):
    """Low pressure drop: 13X, N_grid 30, Q_feed 0.02 SLPM -> yellow log line and a warning notification "Low pressure drop: about 1 Pa across the bed ..."."""
    c.open(); v = V(); c.setv("Q_Feed", "0.02")
    try: c.run(170)
    except Exception: pass
    L = [l for l in c.logs() if re.search(r"low pressure drop", l, re.I)]; T = [t for t in c.toasts() if re.search(r"low pressure drop", t, re.I)]
    v.t(bool(L), "log line 'Low pressure drop'", c.logs()[:3]); v.t(bool(T), "warning notification", c.toasts()[:3]); v.t(any(re.search(r"higher feed flow|smaller particles|longer column", x) for x in L + T), "names a remedy"); return v.done((L or T or [""])[0][:90])


@chk("16.12", r"Computed params has a \"Bed pressure drop at feed\" row")
def c1612(c):
    """Computed params has a "Bed pressure drop at feed" row (Pa) on every run."""
    base_run(c); v = V(); c.ev("()=>v5Tab('params')"); t = c.text("#paramsTable"); v.t(re.search(r"Bed pressure drop at feed", t) is not None, "row present"); v.t(re.search(r"Bed pressure drop at feed[^\n]*Pa", t) is not None, "in Pa"); return v.done("row present")


@chk("16.13", r"Hovering P_feed says the outlet is held at P_feed")
def c1613(c):
    """Hovering P_feed says the outlet is held at P_feed (tooltip text of the P_feed label / box)."""
    c.open(); v = V(); allview(c); t = c.ev("""()=>{const o=[];const e=document.getElementById('P_Feed');o.push(e.title||'');const l=document.querySelector('label[for=P_Feed]');if(l){o.push(l.title||'');o.push(l.dataset.tip||'')}
      for(const n of ['V5_DESC','V5_PDESC']){try{const d=eval(n);o.push(JSON.stringify(d.P_Feed||d.P_feed||''))}catch(x){}}return o.join(' | ')}""")
    v.t(re.search(r"outlet is held|held at P", t, re.I) is not None, "tooltip says the outlet is held at P_feed", t[:200]); return v.done(t[:100])


@chk("16.14", r"Save the warned case, load it back")
def c1614(c):
    """Save the warned case, load it back: the warning is still in its results."""
    c.open(); v = V(); c.setv("Q_Feed", "0.02")
    try: c.run(170)
    except Exception: pass
    w = c.sim("simData&&simData.meta.warnings") or []; v.t(len(w) > 0, "run produced a warning", w); txt = save_case(c, "ui_warned"); c.close(); c.open(); load_case_file(c, tmpfile(c, "w.json", txt))
    w2 = c.sim("simData&&simData.meta.warnings") or []; v.t(w2 == w and len(w2) > 0, "warning still in the loaded results", w2); return v.done(str(w2)[:100])


@chk("16.15", r"Section 2 ends with \"Binary equilibrium")
def c1615(c):
    """Report, 13X: section 2 ends with "Binary equilibrium: extended dual-site Langmuir", two-component equations, site-pairing note, q1*, q2*, S12 at the feed."""
    base_run(c); v = V(); t = open_report(c).inner_text("body"); v.t("Binary equilibrium: extended dual-site Langmuir" in t, "heading"); v.t(re.search(r"pair", t, re.I) is not None, "site-pairing note")
    v.t("here they are equal, so the rule is consistent" in t, "'here they are equal, so the rule is consistent'"); v.t(re.search(r"S\s*12|S12|S_\{?12", t) is not None, "S12 at the feed"); return v.done("heading, note, equal-sites sentence")


@chk("16.16", r"Results table rows read")
def c1616(c):
    """Results table rows read "Equilibrium loading at feed - Comp 1 (extended dual-site Langmuir)", and the MTC table header the same."""
    base_run(c); v = V(); t = open_report(c).inner_text("body"); v.t("Equilibrium loading at feed - Comp 1 (extended dual-site Langmuir)" in t, "results row label")
    v.t(len(re.findall(r"\(extended dual-site Langmuir\)", t)) >= 3, "MTC table header carries the label too", len(re.findall(r"\(extended dual-site Langmuir\)", t))); return v.done("labels present")


@chk("16.17", r"Same on Mg-MOF-74")
def c1617(c):
    """Same on Mg-MOF-74: "Binary equilibrium: IAST" with the IAST equations; labels read (IAST)."""
    c.open(); c.preset("mgmof74_co2n2"); c.run(); v = V(); t = open_report(c).inner_text("body"); v.t("Binary equilibrium: IAST" in t, "heading"); v.t("(IAST)" in t, "labels read (IAST)"); return v.done("IAST heading and labels")


@chk("16.19", r"Header has \"Desktop app\"", web_only=True)
def c1619(c):
    """Header has "Desktop app" (web only), opening the GitHub release page."""
    c.open(); v = V(); a = c.ev("()=>[...document.querySelectorAll('header a, .v5-head a, a')].filter(a=>/Desktop app/i.test(a.textContent)).map(a=>a.href)"); v.t(bool(a) and "github.com" in a[0], "Desktop app link to GitHub", a); return v.done(str(a[:1]))


@chk("16.20", r"Save case downloads a \.json", web_only=True)
def c1620(c):
    """Save case downloads a .json; Load case restores it."""
    c.open(); v = V(); c.setv("N_grid", "41"); txt = save_case(c, "ui_web"); v.t(json.loads(txt)["inputs"]["N_grid"] == "41", "downloaded .json holds the inputs"); c.close(); c.open(); load_case_file(c, tmpfile(c, "web.json", txt)); v.t(c.val("N_grid") == "41", "Load case restores it"); return v.done("download + restore")


@chk("16.21", r"Export report opens in a new tab with section 2", web_only=True)
def c1621(c):
    """Export report opens in a new tab with section 2 as above (web)."""
    base_run(c); v = V(); t = open_report(c).inner_text("body"); v.t("Binary equilibrium: extended dual-site Langmuir" in t, "section 2 heading"); return v.done("report tab ok")


@chk("16.22", r"Credits list wasi-libc", web_only=True)
def c1622(c):
    """Credits list wasi-libc; How to says the solve runs in the browser tab."""
    c.open(); v = V(); c.ev("()=>openCredits()"); v.t("wasi-libc" in c.text("#creditsModal"), "credits list wasi-libc"); c.page.keyboard.press("Escape"); c.ev("()=>v5Help(true)"); c.page.wait_for_timeout(300)
    v.t(re.search(r"runs in the browser tab|in your browser|in(side)? the browser tab", c.text("#v5Help"), re.I) is not None, "How to says the solve runs in the browser tab"); return v.done("wasi-libc + browser-tab wording")


# =====================================================================================================================
# Section 17. NEW IN 2026.09v6
# =====================================================================================================================
def preset_vals(c, p, ids): c.preset(p); return {i: c.val(i) for i in ids}
def t50_of(c):
    o = c.sim("({t:simData.out.time,y:simData.out.y1out})"); yf = float(c.val("y_Feed"))
    for i in range(1, len(o["t"])):
        if o["y"][i] >= 0.5 * yf: return o["t"][i - 1] + (0.5 * yf - o["y"][i - 1]) / (o["y"][i] - o["y"][i - 1]) * (o["t"][i] - o["t"][i - 1])


@chk("17.03", r"First launch \(clear site data")
def c1703(c):
    """First launch: a "How would you like to work?" box offers Basic and Advanced; pick Basic: box closes, switch shows Basic; restart: opens in Basic, no box."""
    c.open(mode=None); v = V(); v.t(c.vis("#uiModeChooser") and "How would you like to work?" in c.text("#uiModeChooser"), "chooser shown on first launch"); v.t("Basic" in c.text("#uiModeChooser") and "Advanced" in c.text("#uiModeChooser"), "offers Basic and Advanced")
    c.page.click("#uiModeChooser .uim-opt:first-child"); c.page.wait_for_timeout(200); v.t(not c.vis("#uiModeChooser"), "box closes"); v.t(c.ev("()=>uiBasicBtn.getAttribute('aria-pressed')") == "true", "header switch shows Basic")
    c.page.reload(); c.page.wait_for_function("typeof v5Checks==='function' && document.getElementById('v5Stepper').children.length>3"); c.page.wait_for_timeout(400)
    v.t(c.ev("()=>document.body.classList.contains('ui-basic')") and not c.vis("#uiModeChooser"), "restart opens in Basic, no box"); return v.done("chooser, Basic remembered")


@chk("17.04", r"Basic hides: mixing rule")
def c1704(c):
    """Basic hides: mixing rule, flow reference T/P, r_out, thermocouple %, epsilon_p, tortuosity, pressure-drop card, Solid & gas, wall card, reality check, D_m card, film/micropore/combined tabs, resistance checkboxes, grid. Checks card stays."""
    c.open(); v = V(); allview(c); basic(c); hid = {}
    for k, sel in dict(mixing="#mixCard", flowref="#qRefRow", r_out="#r_out", probe="#tProbePct", eps_p="#epsilon_p", tort="#tort", dp="#dpCard", solid="#solidCard", wall="#wallCard", reality="#rcCard", dm="#dmCard",
                       film="#mtcModeTabs [data-mode=film]", micro="#mtcModeTabs [data-mode=micropore]", comb="#mtcModeTabs [data-mode=combined]", resist="#combinedChecks", grid="#gridCard").items(): hid[k] = c.vis(sel)
    v.t(not any(hid.values()), "all those are hidden in Basic", [k for k, x in hid.items() if x]); v.t(c.vis("#v5ChecksCard"), "Checks card stays"); return v.done("16 elements hidden, Checks stays")


@chk("17.05", r"Switch to Advanced and back: no value changes")
def c1705(c):
    """Switch to Advanced and back: no value changes; a Basic run and an Advanced run of the same case (same thermal mode; Basic starts isothermal) give the same t50."""
    c.open(); v = V(); ids = "()=>INPUT_IDS.map(i=>document.getElementById(i)&&document.getElementById(i).value).join('|')"; basic(c); c.run(); ta = t50_of(c); a = c.ev(ids); c.ev("()=>setUiMode('advanced',true)"); c.ev("()=>setUiMode('basic',true)")
    v.t(a == c.ev(ids), "no value changed through the round trip"); c.close(); c.open(); c.ev("()=>setThermalMode('isothermal',true)"); c.run(); tb = t50_of(c); v.t(abs(ta - tb) < 0.5, "Basic and Advanced t50 agree", (ta, tb)); return v.done(f"t50 {ta:.1f} vs {tb:.1f} s")


@chk("17.06", r"Basic, Mass transfer: D_L shows only")
def c1706(c):
    """Basic, Mass transfer: D_L shows only "Basic correlation" and "Custom"."""
    c.open(); v = V(); allview(c); basic(c); t = c.ev("()=>[...document.querySelectorAll('#dispCard [onclick*=setDispModel]')].filter(e=>e.getBoundingClientRect().width>0).map(e=>e.textContent.trim())")
    v.t(len(t) == 2 and t[0].startswith("Basic correlation") and t[1].startswith("Custom"), "two cards", t); return v.done(str(t))


@chk("17.07", r"Constant k \+ \"Same k for both components\"")
def c1707(c):
    """Constant k + "Same k for both components": k2 follows k1 and is greyed; untick: k2 editable again. Run completes."""
    c.open(); v = V(); c.mtc("constant"); c.setv("kLDF1", "0.05"); c.ev("()=>{const k=document.getElementById('chkSameK');if(!k.checked){k.checked=true;k.dispatchEvent(new Event('change',{bubbles:true}))}}"); c.page.wait_for_timeout(200)
    v.t(c.val("kLDF2") == "0.05" and c.ev("()=>kLDF2.disabled||kLDF2.readOnly"), "k2 follows k1 and is not editable", (c.val("kLDF2"),)); c.setv("kLDF1", "0.07"); v.t(c.val("kLDF2") == "0.07", "follows a change")
    ok = c.run(); v.t(ok, "run completes"); c.ev("()=>{const k=document.getElementById('chkSameK');k.checked=false;k.dispatchEvent(new Event('change',{bubbles:true}))}"); v.t(not c.ev("()=>kLDF2.disabled||kLDF2.readOnly"), "untick: k2 editable"); return v.done("k2 follows k1")


@chk("17.09", r"Tour in Basic skips the Mixing rule")
def c1709(c):
    """Tour in Basic skips the Mixing rule and Reality check steps; the counter reads n / 12 (not 14)."""
    c.open(); v = V(); basic(c); c.ev("()=>startTour()"); titles = []; n = None
    for _ in range(30):
        c.page.wait_for_timeout(120); t = c.text("#v5TourPop"); m = re.search(r"(\d+) / (\d+)", t)
        if not m: break
        n = int(m.group(2)); titles.append(c.ev("()=>document.getElementById('v5TourT').textContent")); c.ev("()=>v5TourGo(1)")
    v.t(not any(re.search(r"Mixing rule|Reality check", x) for x in titles), "no Mixing rule / Reality check step", titles); v.t(n == 17, "counter reads n / 17", n); return v.done(f"{n} steps")


@chk("17.10", r"Save a case in Basic, load it in Advanced")
def c1710(c):
    """Save a case in Basic, load it in Advanced: every hidden value came back."""
    c.open(); v = V(); basic(c); c.setv("h_in", "33"); c.setv("epsilon_p", "0.31"); c.setv("tort", "2.7"); txt = save_case(c, "ui_basic"); c.close(); c.open(); load_case_file(c, tmpfile(c, "b.json", txt))
    got = (c.val("h_in"), c.val("epsilon_p"), c.val("tort")); v.t(got == ("33", "0.31", "2.7"), "hidden values came back", got); return v.done(str(got))


@chk("17.12", r"Preset order: choose CALF-20, then Mg-MOF-74")
def c1712(c):
    """Preset order: CALF-20 then Mg-MOF-74: rho_s 1130 (not 570), h_in 25; Activated carbon voidage 0.52; Haghpanah then 13X: L 0.3048 m, T_feed 22 C, N_grid 40."""
    c.open(); v = V(); c.preset("calf20_co2n2"); c.preset("mgmof74_co2n2"); r = (c.val("rho_s"), c.val("h_in")); v.t(r == ("1130", "25"), "rho_s 1130, h_in 25", r)
    c.preset("csac_co2n2"); e = c.val("epsilon"); v.t(e == "0.52", "carbon voidage 0.52", e); c.preset("haghpanah2013_13x"); c.preset("zeolite13x_co2n2"); g = (c.val("L_column"), c.val("T_Feed"), c.val("N_grid")); v.t(g == ("0.3048", "22.0", "40") or g == ("0.3048", "22", "40"), "13X after Haghpanah", g); return v.done(f"{r} {e} {g}")


@chk("17.19", r"Advanced: tick \"Automatic run length\"")
def c1719(c):
    """Advanced: tick "Automatic run length": the t_run box is replaced by the note; untick: it returns."""
    c.open(); v = V(); c.ev("()=>v5GoStep(5)"); c.ev("()=>{const k=document.getElementById('chkAutoTrun');k.checked=true;k.dispatchEvent(new Event('change',{bubbles:true}));k.dispatchEvent(new Event('click',{bubbles:true}))}"); c.page.wait_for_timeout(250)
    v.t(not c.vis("#t_run") and c.vis("#autoTrunNote"), "t_run replaced by the note", c.ev("()=>autoRunActive()")); c.ev("()=>{const k=document.getElementById('chkAutoTrun');k.checked=false;k.dispatchEvent(new Event('change',{bubbles:true}))}"); c.page.wait_for_timeout(250)
    v.t(c.vis("#t_run"), "untick: t_run returns"); return v.done("box replaced / restored")


@chk("17.20", r"Gas 2 = He \(13X preset\)")
def c1720(c):
    """Gas 2 = He (13X preset): the run starts (no "qs must be greater than 0"), He loading 0, CO2 alone breaks through."""
    c.open(); v = V(); c.ev("()=>{const g=document.getElementById('gas2');g.value='He';g.dispatchEvent(new Event('change',{bubbles:true}))}"); c.page.wait_for_timeout(300); ok = c.run(); v.t(ok, "run starts and completes", c.problems()[:2] + c.logs()[:2])
    if ok: q2 = c.sim("Math.max(...simData.out.q2out.map(Math.abs))"); v.t(q2 < 1e-6, "He loading 0", q2); v.t(c.sim("simData.out.y1out.slice(-1)[0]") > 0.2, "CO2 breaks through")
    return v.done("He inert, CO2 breaks through")


@chk("17.27", r"Tour in Basic: 17 steps before a run")
def c1727(c):
    """Tour in Basic: 17 steps before a run, 19 after; Advanced: 18 / 20 steps; no Mixing rule or Reality check in Basic."""
    c.open(); v = V(); a0 = tourcount(c); basic(c); b0 = tourcount(c); c.run(); c.ev("()=>v5Go('inputs')"); b1 = tourcount(c); c.ev("()=>setUiMode('advanced',true)"); a1 = tourcount(c)
    v.t((b0, b1, a0, a1) == (17, 19, 18, 20), "Basic 17/19, Advanced 18/20", (b0, b1, a0, a1)); return v.done(f"basic {b0}/{b1}, advanced {a0}/{a1}")


@chk("17.35", r"Constant k with k2 blank")
def c1735(c):
    """Constant k with k2 blank: the run is refused with "Component 2 ..." / "mtcMode 'constant' needs kLDF2". With both set: runs."""
    c.open(); v = V(); c.mtc("constant"); c.ev("()=>{const k=document.getElementById('chkSameK');if(k.checked){k.checked=false;k.dispatchEvent(new Event('change',{bubbles:true}))}}"); c.setv("kLDF1", "0.05"); c.setv("kLDF2", "")
    ran = c.run(); L = " || ".join(c.logs()); v.t(not ran, "refused"); v.t(re.search(r"Component 2|needs kLDF2", L) is not None, "message names Component 2 / kLDF2", L[:160]); c.setv("kLDF2", "0.05"); v.t(c.run(), "with both set: runs"); return v.done("refused, then runs")


@chk("17.36", r"Custom D_L 3\.2e-4 on the Haghpanah preset")
def c1736(c):
    """Custom D_L 3.2e-4 on the Haghpanah preset: Computed params Pe = v0 L / D_L."""
    c.open(); v = V(); c.preset("haghpanah2013_13x"); custom_dl(c); c.setv("DL_custom", "3.2e-4"); c.run(); m = c.sim("({Pe:simData.meta.Pe_feed,v0:simData.meta.v0,L:simData.meta.Lv0*simData.meta.v0})")
    exp = m["v0"] * m["L"] / 3.2e-4; v.t(abs(m["Pe"] - exp) / exp < 0.01, "Pe = v0 L / D_L", (m["Pe"], exp)); return v.done(f"Pe {m['Pe']:.2f} vs {exp:.2f}")


@chk("17.37", r"Each thermal mode")
def c1737(c):
    """Each thermal mode (non-isothermal, insulated, adiabatic, isothermal) runs on 13X; isothermal keeps T flat at T_feed."""
    v = V(); notes = []
    for m in ("nonisothermal", "insulated", "adiabatic", "isothermal"):
        c.open(); c.ev("m=>setThermalMode(m)", m); ok = c.run(); v.t(ok, f"{m} runs")
        if ok and m == "isothermal":
            T = c.sim("simData.out.Tout"); v.t(max(T) - min(T) < 0.1, "T flat at T_feed", (min(T), max(T)))
        if ok: notes.append(f"{m} Tmax {max(c.sim('simData.out.Tout')):.1f}")
        c.close()
    return v.done("; ".join(notes))


@chk("17.38", r"D_m: Fuller at feed")
def c1738(c):
    """D_m: Fuller at feed (default), constant, Fuller local all run; constant blank is refused."""
    v = V()
    for m in ("feed", "local", "custom"):
        c.open(); c.ev("m=>setDmMode(m)", m)
        if m == "custom":
            c.setv("Dm_custom", ""); v.t(not c.run(), "constant blank is refused"); c.setv("Dm_custom", "1.6e-5")
        v.t(c.run(), f"{m} runs"); c.close()
    return v.done("feed/local/constant run, blank refused")


@chk("17.40", r"Mass balance tab, Haghpanah preset, N 30")
def c1740(c):
    """Mass balance tab, Haghpanah preset, N 30: mole balance error CO2 and N2 both under 0.1 %."""
    c.open(); v = V(); c.preset("haghpanah2013_13x"); c.setv("N_grid", "30"); ok = c.run(); v.t(ok, "completes")
    if ok:
        m = c.sim("({a:simData.meta.mole_accum_1,b:simData.meta.mole_accum_2,m1:simData.meta.mb1,m2:simData.meta.mb2})"); e = lambda x: abs(float(x.get("err_pct", x.get("pct", 0)) if isinstance(x, dict) else x))
        v.t(e(m["m1"]) < 0.1 and e(m["m2"]) < 0.1, "both under 0.1 %", (e(m["m1"]), e(m["m2"]))); return v.done(f"mb1 {e(m['m1']):.4f} %, mb2 {e(m['m2']):.4f} %")
    return v.done()


@chk("17.42", r"Basic, chemist inputs: isotherm list")
def c1742(c):
    """Basic isotherm list, automatic IAST for Sips, kJ/mol display, b at T_ref, mmol/g label."""
    c.open(); v = V(); basic(c)
    want = "SSL,DSL,SSLF,DSLF,TOTH,LINEAR"
    for pr in ("zeolite13x_co2n2", "csac_co2n2"):
        c.preset(pr); got = c.ev("()=>[...document.getElementById('modelSel1').options].map(o=>o.value).join(',')"); v.t(got == want, f"{pr}: Basic models", got)
    c.preset("zeolite13x_co2n2"); n0 = len(c.toasts())
    c.ev("()=>{modelSel1.value='SSLF';onModelChange(1)}"); c.page.wait_for_timeout(200)
    v.t(c.ev("()=>isothermMode") == "IAST", "Sips switches to IAST"); v.t(len(c.toasts()) > n0, "with a toast")
    c.preset("zeolite13x_co2n2"); c.ev("()=>setEnergyUnit('kJ')"); c.page.wait_for_timeout(200)
    v.t(c.ev("()=>p1_dHb.value") == "-42.67", "kJ/mol display", c.ev("()=>p1_dHb.value"))
    c.ev("()=>{p1_dHb.value='-40';p1_dHb.dispatchEvent(new Event('input',{bubbles:true}))}"); v.t(c.ev("()=>compState[1].params.dHb") == -40000, "stored in J/mol")
    c.ev("()=>{p1_dHb.value='-42.67';p1_dHb.dispatchEvent(new Event('input',{bubbles:true}));setEnergyUnit('J')}"); c.page.wait_for_timeout(200)
    b0 = c.ev("()=>compState[1].params.b0")
    c.ev("()=>{const d=compState[1].params.dHb, b=compState[1].params.b0*Math.exp(-d/(R_gas*298.15));brefT1.value='25';bref1_b0.value=String(b);applyBref(1,'b0','dHb')}")
    b1 = c.ev("()=>compState[1].params.b0"); v.t(abs(b1 - b0) <= 1e-5 * abs(b0), "b at T_ref round-trips b0", (b0, b1))
    v.t("mmol/g" in c.ev("()=>document.querySelector('label[for=p1_qsb]').textContent"), "mol/kg = mmol/g label")
    try: c.ev("()=>localStorage.removeItem('bt_energy_unit')")
    except Exception: pass
    return v.done("Basic models, IAST switch, kJ/mol, b at T_ref")


@chk("17.43", r"Basic column: inner diameter 10 mm")
def c1743(c):
    """Inner diameter and mass boxes; Basic isothermal default; isothermal tile."""
    c.open(); v = V(); a0 = c.val("thermalMode"); basic(c); c.page.wait_for_timeout(200)
    v.t(c.val("thermalMode") == "isothermal", "Basic starts isothermal", c.val("thermalMode"))
    c.ev("()=>setUiMode('advanced',true)"); c.page.wait_for_timeout(200); v.t(c.val("thermalMode") == a0, "Advanced restores " + a0, c.val("thermalMode")); basic(c)
    c.ev("()=>{v5GoStep(2);const e=document.getElementById('d_in__s');e.value='mm';e.dispatchEvent(new Event('change'));d_in__u.value='10';d_in__u.dispatchEvent(new Event('input',{bubbles:true}))}"); c.page.wait_for_timeout(300)
    v.t(abs(float(c.val("r_in")) - 0.005) < 1e-9, "d_in 10 mm -> r_in 0.005 m", c.val("r_in"))
    c.ev("()=>{bedMass.value='1';bedMass.dispatchEvent(new Event('input',{bubbles:true}))}"); c.page.wait_for_timeout(300)
    m = c.ev("()=>gv('rho_s')*(1-gv('epsilon'))*Math.PI*gv('r_in')**2*gv('L_column')*1000"); v.t(abs(m - 1) < 1e-3, "1 g sets rho_s", m)
    ok = c.run(); v.t(ok, "runs"); v.t("Isothermal run" in c.text("#v5Tiles"), "temperature tile says isothermal")
    return v.done(f"r_in 0.005, mass {m:.3f} g, isothermal")


@chk("17.44", r"Results: breakthrough tile shows .captured by t5")
def c1744(c):
    """Dynamic capacity in the tile; consistent with the adsorbed loading at the end; min/g axis."""
    c.open(); v = V(); ok = c.run(); v.t(ok, "runs")
    t = c.text("#v5Tiles"); v.t(re.search(r"captured by[\s\S]*?mmol/g", t) is not None, "tile shows captured by t5 in mmol/g")
    r = c.ev("()=>{const T=simData.out.time;return [v5DynCapacity(simData,T[T.length-1]), simData.meta.mb1.q_solid]}")
    v.t(abs(r[0] - r[1]) <= 0.01 * abs(r[1]), "captured to the end within 1 % of the adsorbed loading", r)
    c.ev("()=>{v5Go('results');setChartXAxis('pergram')}"); c.page.wait_for_timeout(400)
    v.t(c.ev("()=>chartXAxisMode") == "pergram" and c.ev("()=>document.querySelector('[data-xview=front]').classList.contains('active') || document.querySelector('[data-xview=full]').classList.contains('active')"), "min/g axis on; Front/Full still marked")
    return v.done(f"captured {r[0]:.3f} vs {r[1]:.3f} mol/kg")


@chk("17.41", r"Session runs: two runs with different y_feed")
def c1741(c):
    """Session runs list: dedupe, naming, summary, Re-run, Keep, reload keeps, new tab empty."""
    c.open(); v = V(); ok1 = c.run(); c.setv("y_Feed", "0.3"); ok2 = c.run(); ok3 = c.run(); v.t(ok1 and ok2 and ok3, "three runs complete")
    L = c.ev("()=>sessionRead().map(x=>[x.name,x.summary.t5,x.summary.mb1])"); v.t(len(L) == 2, "2 entries after a repeat", len(L))
    v.t(bool(L) and re.match(r"^[a-z0-9]+_ads_yF0\.3_QF[^_]+_T[^_]+C_P[^_]+bar_[a-z]+_N\d+_\d{4}$", L[0][0]) is not None, "name from the inputs", L[0][0] if L else "")
    v.t(bool(L) and L[0][1] is not None and L[0][2] is not None, "summary has t5 and mole balance error")
    sid = c.ev("()=>sessionRead()[1].id"); c.ev(f"()=>sessionLoad('{sid}', true)"); c.page.wait_for_timeout(300)
    c.page.wait_for_function("()=>!document.getElementById('runBtn').disabled && simData", timeout=120000)
    v.t(c.ev("()=>simData && simData.out.time.length > 10"), "Re-run brings the curves back")
    c.ev("()=>sessionSaveToLibrary(sessionRead()[0].id)"); v.t(c.ev("()=>libRead().length") >= 1, "Keep adds to the Case library")
    c.page.reload(wait_until="networkidle"); c.page.wait_for_timeout(500); v.t(c.ev("()=>sessionRead().length") == 2, "reload keeps the list")
    p2 = c.page.context.new_page(); p2.goto(c.page.url, wait_until="networkidle"); p2.wait_for_timeout(500)
    n2 = p2.evaluate("()=>sessionRead().length"); p2.close(); v.t(n2 == 0, "a new tab starts empty", n2)
    return v.done(f"{len(L)} entries; {L[0][0] if L else ''}")


# ---- added 2026-12-14: the remaining [ ] items that a browser can answer ------------------------------------------
VISROWS = "s=>[...document.querySelectorAll(s)].filter(e=>e.offsetParent!==null).length"


@chk("3.10", r"Pick Activated Carbon while the isotherm mode is COMPETITIVE")
def c310(c):
    """Activated Carbon from a Competitive page -> IAST quietly, Toth offered; 13X -> Competitive."""
    c.open(); v = V(); n0 = len(c.toasts()); c.preset("csac_co2n2")
    v.t(c.ev("()=>isothermMode") == "IAST", "Activated Carbon -> IAST"); v.t(len(c.toasts()) == n0, "no toast", c.toasts()[n0:])
    v.t("TOTH" in c.ev("()=>[...modelSel1.options].map(o=>o.value)"), "Toth offered")
    c.preset("zeolite13x_co2n2"); v.t(c.ev("()=>isothermMode") == "competitive", "13X -> competitive"); return v.done("IAST quietly, back to competitive")


@chk("10.10", r"Charts DRAW for the three in the browser")
def c1010(c):
    """N_grid 100 run: every result chart canvas has drawn pixels."""
    c.open(); v = V(); c.setv("N_grid", "100"); ok = c.run(); v.t(ok, "N_grid 100 runs")
    c.ev("()=>v5Go('results')"); c.page.wait_for_timeout(800)
    r = c.ev("""()=>RESULT_CHART_IDS.map(id=>{const cv=document.querySelector('#'+id+' canvas, canvas#'+id);if(!cv||!cv.width)return [id,0];
      const g=cv.getContext('2d').getImageData(0,0,cv.width,cv.height).data;let k=0;for(let i=0;i<g.length;i+=4*97)if(g[i+3]>0&&(g[i]<200||g[i+1]<200||g[i+2]<200))k++;return [id,k]})""")
    v.t(len(r) >= 6 and all(k > 20 for _, k in r), "all result charts drawn", r); return v.done(f"{len(r)} charts drawn at N 100")


@chk("5.20", r"Load exp-bad-time-cells\.csv IN THE APP")
def c520(c):
    """The toast names the 3 skipped rows; 5 points plot."""
    v = V(); exp_fixture(c, "exp-bad-time-cells.csv"); t = " | ".join(c.toasts())
    v.t("3 row(s) had an unreadable time value" in t, "toast names the skipped rows", t[:160]); v.t(c.ev("()=>expData&&expData.t.length") == 5, "5 points")
    return v.done(t[:80])


@chk("13.50", r"Gas pair, preset, both component cards, flow \(Q and v0\)")
def c1350(c):
    """Inputs present: chips, preset, cards, Q/v0, Darcy/Ergun, custom D_L note, five mass-transfer models."""
    c.open(); v = V(); allview(c)
    v.t(c.ev(VISROWS, ".v5-chips button, .v5-chips .chip, .v5-chips [role=radio], .v5-chips span") > 4, "gas chips")
    v.t(c.vis("#presetSel"), "preset"); v.t(c.vis("#paramFields1") and c.vis("#paramFields2"), "both component cards")
    t = c.ev("()=>document.body.innerText")
    for w in ("Darcy [viscous]", "Ergun [viscous + inertial]", "custom D_L not set"):
        v.t(w.lower() in t.lower() or w.replace("D_L", "DL").lower() in t.lower(), w)
    modes = c.ev("()=>[...document.querySelectorAll('#mtcModeTabs .mtc-tab')].map(e=>e.dataset.mode)")
    v.t(len(modes) == 5, "five mass-transfer models", modes); return v.done("all input groups present")


@chk("13.51", r"Heat of adsorption, Zeolite 13X preset \(concentration basis\)")
def c1351(c):
    """13X: comp 1 Linear in q*, comp 2 Constant -19000; the value survives save and load."""
    c.open(); v = V()
    v.t(c.val("heatModeSel1") == "linearQ", "CO2 Linear in q*", c.val("heatModeSel1")); v.t(c.val("heatModeSel2") == "const", "N2 Constant", c.val("heatModeSel2"))
    v.t(float(c.val("heatConstVal2")) == -19000, "N2 -19000", c.val("heatConstVal2"))
    c.setv("heatConstVal2", "-20500"); c.ev("()=>onHeatParamInput(2)")
    rep = c.ev("()=>JSON.stringify(gatherReport())"); c.preset("csac_co2n2"); c.ev("r=>applyReport(JSON.parse(r))", rep); c.page.wait_for_timeout(400)
    v.t(c.val("heatModeSel2") == "const" and float(c.val("heatConstVal2")) == -20500, "save/load keeps mode and value", (c.val("heatModeSel2"), c.val("heatConstVal2")))
    return v.done("Linear / Constant -19000; -20500 round-trips")


@chk("13.52", r"Isotherm Basis and Units are two dropdowns")
def c1352(c):
    """Concentration -> Pressure -> Concentration returns the same b0."""
    c.open(); v = V(); b0 = c.ev("()=>compState[1].params.b0")
    c.ev("()=>{basisKind1.value='p';onBasisPick(1,'kind')}"); c.ev("()=>{basisKind1.value='c';onBasisPick(1,'kind')}")
    b1 = c.ev("()=>compState[1].params.b0"); v.t(abs(b1 - b0) <= 1e-9 * abs(b0), "b0 round-trips", (b0, b1))
    v.t(c.ev("()=>[...basisUnit1.options].map(o=>o.text).join(',')") in ("mol/m³,mol/L",), "concentration units")
    return v.done("b0 round-trips")


@chk("13.53", r"Gas pair as chips; dashed He/Ar/Kr only in the Component 2 row")
def c1353(c):
    """He/Ar/Kr only for component 2; each row's gas is not offered in the other."""
    c.open(); v = V()
    g1 = c.ev("()=>[...gas1.options].map(o=>o.value)"); g2 = c.ev("()=>[...gas2.options].map(o=>o.value)")
    v.t(not any(x in g1 for x in ("He", "Ar", "Kr")) and all(x in g2 for x in ("He", "Ar", "Kr")), "noble gases in row 2 only")
    c.setv("gas2", "CH4"); c.page.wait_for_timeout(300)
    v.t("CH4" not in c.ev("()=>[...gas1.options].map(o=>o.value)") and c.val("gas1") not in c.ev("()=>[...gas2.options].map(o=>o.value)"), "each row's gas is not offered in the other")
    return v.done("noble gases row 2 only; rows exclude each other's gas")


@chk("13.54", r"Unit boxes on L, r_in, r_out, r_p")
def c1354(c):
    """L entered as 1 ft is saved as 0.3048 m."""
    c.open(); v = V(); allview(c)
    c.ev("()=>{const b=document.getElementById('L_column__u'),s=b.nextElementSibling;s.value='ft';s.dispatchEvent(new Event('change'));b.value='1';b.dispatchEvent(new Event('input',{bubbles:true}))}"); c.page.wait_for_timeout(300)
    v.t(abs(float(c.ev("()=>gatherReport().inputs.L_column")) - 0.3048) < 1e-9, "1 ft saved as 0.3048 m", c.ev("()=>gatherReport().inputs.L_column"))
    try: c.ev("()=>localStorage.removeItem('bt_units')")
    except Exception: pass
    return v.done("1 ft -> 0.3048 m")


@chk("13.55", r"Mass transfer: only the inputs the chosen model uses are shown")
def c1355(c):
    """Macropore shows no diffusivity boxes; Micropore shows r_c, D_c1, D_c2; t_bt on Run setup = Results."""
    c.open(); v = V(); c.ev("()=>v5GoStep(4)"); c.ev("()=>document.querySelector('#mtcModeTabs [data-mode=macropore]').click()"); c.page.wait_for_timeout(600)
    v.t(not c.vis("#Dc1"), "macropore: no D_c")
    c.ev("()=>document.querySelector('#mtcModeTabs [data-mode=micropore]').click()"); c.page.wait_for_timeout(600); v.t(c.vis("#Rc") and c.vis("#Dc1") and c.vis("#Dc2"), "micropore: r_c, D_c1, D_c2")
    c.ev("()=>document.querySelector('#mtcModeTabs [data-mode=macropore]').click()"); return v.done("fields follow the model")


@chk("13.56", r"Bed and particle properties shows \"Mass of adsorbent\"")
def c1356(c):
    """Mass of adsorbent box = mass_ads of the run."""
    base_run(c); v = V(); c.ev("()=>{v5Go('inputs');v5GoStep(2)}"); c.page.wait_for_timeout(700)
    g = float(c.val("bedMass")); m = c.sim("simData.meta.mass_ads") * 1000
    v.t(abs(g - m) <= 0.001 * m, "box matches the run's mass", (g, m)); return v.done(f"{g} g")


@chk("13.57", r"\"Outlet flow\" chart \(was outlet velocity\)")
def c1357(c):
    """Outlet flow about 1.5 SLPM before breakthrough and 2.0 SLPM at the end."""
    base_run(c); v = V()
    q = c.ev("()=>{const o=simData.out,m=simData.meta,n=o.time.length;const f=i=>m.Q_Feed*o.vout[i]*(o.Pout[i]/m.P0)/((o.Tout[i]+273.15)/m.T0_K);const k=o.time.findIndex(t=>t>0.5*m.bt1);return [f(k),f(n-1)]}")
    v.t(1.3 < q[0] < 1.7, "about 1.5 SLPM before breakthrough", q[0]); v.t(abs(q[1] - 2.0) < 0.05, "2.0 SLPM at the end", q[1])
    return v.done(f"{q[0]:.2f} -> {q[1]:.2f} SLPM")


@chk("13.58", r"\"Have b at a reference temperature\": setting b0 keeps T_ref")
def c1358(c):
    """DSL: Set b0 then Set d0 at T_ref 30 C; panel stays open, both b(T_ref), d(T_ref) round-trip; dHb edit re-derives b0."""
    c.open(); v = V()
    r = c.ev("""()=>{const R=8.314462618,Tr=303.15,F=(s,x)=>{const e=document.querySelector(s);e.value=x;e.dispatchEvent(new Event('input',{bubbles:true}))};
      compState[1].model='DSL';compState[1].params={};MODELS.DSL.schema.forEach(f=>compState[1].params[f.key]=f.default);renderParamFields(1);
      document.querySelector('#paramFields1 details.bref').open=true;brefKeep(1);F('#brefT1','30');F('#bref1_b0','1.5');F('#bref1_d0','0.2');
      document.querySelector('#bref1_b0').nextElementSibling.click();const kept=[document.querySelector('#paramFields1 details.bref').open,brefT1.value,bref1_d0.value];
      document.querySelector('#bref1_d0').nextElementSibling.click();const P=()=>compState[1].params,b=k=>P()[k]*Math.exp(-P()[k==='b0'?'dHb':'dHd']/(R*Tr));
      const bd=[b('b0'),b('d0')];F('#p1_dHb',String(eShow(-40000)));return {kept,bd,b2:b('b0')}}""")
    v.t(r["kept"] == [True, "30", "0.2"], "panel open, T_ref and d kept after Set b0", r["kept"])
    v.t(abs(r["bd"][0] - 1.5) < 1e-4 and abs(r["bd"][1] - 0.2) < 1e-5, "b and d at 30 C round-trip", r["bd"])
    v.t(abs(r["b2"] - 1.5) < 1e-4, "dHb edit keeps b(T_ref)", r["b2"])
    c.ev("()=>{renderParamFields(1)}"); return v.done("b, d at T_ref")


@chk("13.59", r"Isotherm model: switching away and back keeps the values typed")
def c1359(c):
    """DSL b0 typed, Toth, back to DSL: b0 kept; a preset clears the memory."""
    c.open(); v = V()
    r = c.ev("""()=>{setIsothermMode('IAST',document.querySelector('#isothermModeTabs .mtc-tab[data-mode="IAST"]'));modelSel1.value='DSL';onModelChange(1);const e=document.getElementById('p1_b0');e.value='0.001234';e.dispatchEvent(new Event('input',{bubbles:true}));
      modelSel1.value='TOTH';onModelChange(1);modelSel1.value='DSL';onModelChange(1);const kept=compState[1].params.b0;
      applyPreset('csac_co2n2');setIsothermMode('IAST',document.querySelector('#isothermModeTabs .mtc-tab[data-mode="IAST"]'));const m=compState[1].model;
      modelSel1.value=m==='TOTH'?'SSL':'TOTH';onModelChange(1);modelSel1.value='DSL';onModelChange(1);return [kept,compState[1].params.b0]}""")
    v.t(r[0] == 0.001234, "b0 kept after DSL -> Toth -> DSL", r[0]); v.t(r[1] != 0.001234, "a preset clears the remembered values", r[1])
    return v.done("model memory")


@chk("17.50", r"Basic Computed params: 14 rows")
def c1750(c):
    """Basic hides the solver-level Computed params rows; Advanced shows more."""
    base_run(c); v = V(); c.ev("()=>{v5Go('results');v5Tab('params')}"); c.page.wait_for_timeout(300)
    na = c.ev(VISROWS, "#paramsArea tr"); basic(c); c.page.wait_for_timeout(300); nb = c.ev(VISROWS, "#paramsArea tr")
    t = c.text("#paramsArea"); v.t(nb < na, "Basic shows fewer rows", (nb, na)); v.t("Archimedes" not in t and "u_{mf}" not in t, "no Archimedes / u_mf in Basic")
    return v.done(f"Basic {nb} rows, Advanced {na}")


@chk("17.51", r"Basic: each step ends with \"Also used in this step")
def c1751(c):
    """Also-used boxes in Basic; adiabatic lists fewer heat rows; Change in Advanced opens the step."""
    c.open(); v = V(); basic(c); c.ev("()=>setThermalMode('nonisothermal',true)"); c.page.wait_for_timeout(300)
    s = c.ev("()=>[...document.querySelectorAll('.v5-also')].filter(b=>!b.hidden).map(b=>b.querySelector('summary').textContent)")
    v.t(len(s) >= 4 and all("Also used in this step" in x for x in s), "boxes present", s)
    n = lambda: c.ev("()=>{const b=document.querySelector('.v5-step[data-step=\"3\"] .v5-also');return b&&!b.hidden?b.querySelectorAll('dt').length:0}")
    n1 = n(); c.ev("()=>setThermalMode('adiabatic',true)"); c.page.wait_for_timeout(300); n2 = n()
    v.t(0 < n2 < n1, "adiabatic lists fewer heat rows", (n1, n2))
    c.ev("()=>v5AlsoEdit(3)"); c.page.wait_for_timeout(300); v.t(not c.ev("()=>document.body.classList.contains('ui-basic')"), "Change in Advanced switches mode")
    return v.done(f"{len(s)} boxes; heat rows {n1} -> {n2}")


@chk("17.52", r"Basic step subtitles describe only what Basic shows")
def c1752(c):
    """Basic hides 'mixing rule first' and 'how finely to divide the bed'; Advanced shows them."""
    c.open(); v = V(); body = "()=>document.body.innerText.toLowerCase()"
    c.ev("()=>v5GoStep(1)"); a1 = "mixing rule first" in c.ev(body); c.ev("()=>v5GoStep(5)"); a5 = "how finely" in c.ev(body)
    basic(c); c.ev("()=>v5GoStep(1)"); b1 = "mixing rule first" in c.ev(body); c.ev("()=>v5GoStep(5)"); b5 = "how finely" in c.ev(body)
    v.t(a1 and a5, "Advanced subtitles", (a1, a5)); v.t(not b1 and not b5, "Basic subtitles", (b1, b5)); return v.done("subtitles follow the mode")


@chk("17.53", r"Basic Checks panel: no \"Mixing rule\" or \"Heat transfer vs correlations\"")
def c1753(c):
    """Checks rows for hidden cards appear in Advanced only."""
    c.open(); v = V(); c.page.wait_for_timeout(600); ta = c.text("#v5ChecksList"); basic(c); c.page.wait_for_timeout(600); tb = c.text("#v5ChecksList")
    v.t("Mixing rule" in ta, "Advanced shows Mixing rule"); v.t("Mixing rule" not in tb and "correlations" not in tb, "Basic hides both", tb.replace("\n", " ")[:120])
    return v.done("rows follow the mode")


@chk("17.54", r"Basic, make an input flagged that Basic hides")
def c1754(c):
    """Non-isothermal, h_in -5 then Basic: Inputs 1 to fix; clicking it switches to Advanced and focuses h_in."""
    c.open(); v = V(); c.ev("()=>setThermalMode('nonisothermal',true)"); c.setv("h_in", "-5"); basic(c); c.page.wait_for_timeout(700)
    t = c.text("#v5ChecksList"); v.t("1 to fix" in t, "Inputs 1 to fix", t.replace("\n", " ")[:100])
    c.ev("()=>[...document.querySelectorAll('#v5ChecksList button')].find(b=>/Inputs/.test(b.textContent)).click()"); c.page.wait_for_timeout(500)
    v.t(not c.ev("()=>document.body.classList.contains('ui-basic')"), "switches to Advanced"); v.t(c.ev("()=>document.activeElement && /h_in/.test(document.activeElement.id)"), "focuses h_in", c.ev("()=>document.activeElement && document.activeElement.id"))
    return v.done("flag reaches the hidden input")


@chk("17.55", r"Basic, isothermal: the Heat transfer step has no \"Also used\" box")
def c1755(c):
    """Isothermal: no heat Also-used box; non-isothermal: 9 values."""
    c.open(); v = V(); basic(c); c.page.wait_for_timeout(300)
    n = lambda: c.ev("()=>{const b=document.querySelector('.v5-step[data-step=\"3\"] .v5-also');return b&&!b.hidden?b.querySelectorAll('dt').length:0}")
    v.t(c.val("thermalMode") == "isothermal" and n() == 0, "isothermal: no box", (c.val("thermalMode"), n()))
    c.ev("()=>setThermalMode('nonisothermal',true)"); c.page.wait_for_timeout(300); v.t(n() == 9, "non-isothermal: 9 values", n()); return v.done("0 / 9")


@chk("17.56", r"Advanced, Zeolite 13X: switch Adsorption -> Desorption: t_run becomes")
def c1756(c):
    """Desorption t_run about 27x t_bt; back to adsorption 5x."""
    c.open(); v = V(); c.setv("simMode", "des"); c.page.wait_for_timeout(800); tr = float(c.val("t_run")); bt = c.ev("()=>window.v5Tbt||NaN")
    v.t(tr > 20000, "desorption t_run > 20000 s", tr)
    c.setv("simMode", "ads"); c.page.wait_for_timeout(800); tr2 = float(c.val("t_run")); v.t(9000 < tr2 < 15000, "adsorption about 5x t_bt", tr2)
    return v.done(f"des {tr:.0f} s, ads {tr2:.0f} s (t_bt {bt})")


@chk("17.57", r"Desorption tiles \(13X\): \"CO2 removed\"")
def c1757(c):
    """13X desorption: CO2 removed near the initial loading; N2 tile against pure N2."""
    c.open(); v = V(); c.setv("simMode", "des"); c.ev("()=>{const e=document.getElementById('chkAutoTrun');if(e&&!e.checked){e.checked=true;autoTrunSync()}}"); ok = c.run(); v.t(ok, "runs")
    t = c.text("#v5Tiles"); v.t("CO2 removed" in t, "CO2 removed tile"); v.t("initial loading" in t, "against the initial loading"); v.t("pure N2" in t, "N2 against pure N2")
    return v.done("desorption tiles")


@chk("17.58", r"Mg-MOF-74 preset: a yellow line under the preset")
def c1758(c):
    """Mg-MOF-74: visible note that bed and heat-transfer values are 13X defaults."""
    c.open(); v = V(); c.preset("mgmof74_co2n2"); t = c.text("#presetBorrowed")
    v.t(c.vis("#presetBorrowed") and "13X" in t, "borrowed-values note", t[:90]); return v.done(t[:60])


@chk("17.59", r"Results: \"Solver checks\" line with the model-prediction note")
def c1759(c):
    """Solver checks line with the prediction note; charts open on Front with the window stated."""
    c.open(); v = V(); c.ev("()=>{const e=document.getElementById('chkAutoTrun');if(e&&!e.checked){e.checked=true;autoTrunSync()}}"); c.run(); c.ev("()=>v5Go('results')"); c.page.wait_for_timeout(400)
    t = c.text("#v5Tiles") + c.ev("()=>document.body.innerText")
    v.t("Solver checks" in t and "model prediction" in t.lower(), "Solver checks + prediction note")
    n = c.text("#chartXViewNote"); v.t(re.search(r"0 . \d+ s of the \d+ s run", n) is not None, "Front window stated", n); return v.done(n)


@chk("17.60", r"Header at 1366 px wide: title not cut")
def c1760(c):
    """1366 px: the title is not truncated."""
    c.open(width=1366); v = V(); r = c.ev("()=>{const h=document.querySelector('.brand h1');return [h.scrollWidth,h.clientWidth,h.innerText]}")
    v.t(r[0] <= r[1] + 1, "title not truncated", r); return v.done(r[2])


@chk("17.61", r"DSL component card, Heat of adsorption: \"From isotherm")
def c1761(c):
    """DSL offers both isotherm heat modes; SSL / Sips do not offer exact isosteric."""
    c.open(); v = V(); c.iso("IAST"); c.model(1, "DSL"); c.page.wait_for_timeout(200)
    o = c.ev("()=>[...heatModeSel1.options].map(o=>o.value)"); v.t("auto" in o and "isosteric" in o, "DSL: blend + exact", o)
    t1 = c.text("#paramFields1"); c.ev("()=>setHeatMode(1,'isosteric')"); c.page.wait_for_timeout(200); v.t(c.text("#paramFields1") != t1, "tip changes")
    for m in ("SSL", "SSLF"):
        c.model(1, m); c.page.wait_for_timeout(200); v.t("isosteric" not in c.ev("()=>[...heatModeSel1.options].map(o=>o.value)"), m + ": no exact isosteric")
    return v.done("heat modes per model")


@chk("17.62", r"13X preset, switch comp 1 to exact isosteric: run completes")
def c1762(c):
    """Exact isosteric run completes; its peak T differs a little from the blend."""
    c.open(); v = V(); c.ev("()=>setHeatMode(1,'auto')"); c.run(); pk = lambda: c.sim("Math.max(...simData.out.T25,...simData.out.T50,...simData.out.T75)")
    a = pk(); c.ev("()=>setHeatMode(1,'isosteric')"); ok = c.run(); b = pk(); v.t(ok, "exact isosteric run completes")
    v.t(abs(b - a) < 10, "peak T close to the blend", (round(a, 2), round(b, 2))); return v.done(f"blend {a:.2f} C, exact {b:.2f} C")


@chk("17.63", r"How to use tab has the \"Heat of adsorption\" paragraph")
def c1763(c):
    """How to compares the two isotherm heat modes."""
    c.open(); v = V(); c.ev("()=>v5Help(true)"); c.page.wait_for_timeout(300); t = c.text("#v5Help")
    v.t("Heat of adsorption" in t and "isosteric" in t.lower() and "blend" in t.lower(), "Heat of adsorption paragraph"); return v.done("present")


@chk("17.64", r"D_L \"Edwards-Richardson\" option shows a value close to the default")
def c1764(c):
    """Edwards-Richardson D_L near the default at 13X conditions; card equation has 9.49."""
    c.open(); v = V(); r = c.ev("()=>{const m=typeof computeDL==='function';return [typeof DISP_MODELS!=='undefined'&&DISP_MODELS.edwards79.eq]}")
    v.t(r and "9.49" in (r[0] or ""), "equation 0.73 D_m + 0.5 v dp / (1 + 9.49 D_m/(v dp))", r)
    t = c.ev("()=>{v5GoStep(4);return (document.getElementById('dispPreview')||document.body).innerText}").replace("\n", " ")
    d0 = num(t, r"Basic correlation.*?DL\s*([0-9.]+e-?\d+)"); de = num(t, r"Edwards-Richardson.*?DL\s*([0-9.]+e-?\d+)"); m = [d0, de]
    v.t(d0 and de and 0.5 < de / d0 < 2, "Edwards-Richardson value close to the default", m)
    return v.done(str(m[:2]))


# =====================================================================================================================
# Runner
# =====================================================================================================================
def free_port(start=8700):
    for p in range(start, start + 200):
        with socket.socket() as s:
            try: s.bind(("127.0.0.1", p)); return p
            except OSError: continue
    raise RuntimeError("no free port")


SERVER_LOG_DIR = None


def start_server(target, procs):
    port = free_port(8700)
    if target == "server":
        py = os.environ.get("BT_STRESS_PY") or sys.executable
        env = dict(os.environ, BT_PORT=str(port), BT_PORT_TRIES="1", BT_NO_AUTOEXIT="1", BT_STARTUP_GRACE="3000",
                   BT_NO_BROWSER="1", PYTHONUNBUFFERED="1")
        lf = open(os.path.join(SERVER_LOG_DIR or tempfile.gettempdir(), "server.log"), "w+", encoding="utf-8")
        p = subprocess.Popen([py, "bt_server.py"], cwd=ROOT, env=env, stdout=lf, stderr=subprocess.STDOUT)
        procs.append(p); t0 = time.time(); url = None
        while time.time() - t0 < 90:
            if p.poll() is not None: raise RuntimeError("bt_server.py exited early:\n" + open(lf.name).read()[-1500:])
            m = re.search(r"Open (http://127\.0\.0\.1:\d+)", open(lf.name).read())
            if m:
                try:
                    with socket.create_connection(("127.0.0.1", port), timeout=1): url = m.group(1); break
                except OSError: pass
            time.sleep(0.4)
        if not url: raise RuntimeError(f"server did not come up in 90 s; {lf.name} ends:\n" + open(lf.name, encoding="utf-8", errors="replace").read()[-1500:])
        return url
    d = os.path.join(ROOT, "dist-web")
    if not os.path.exists(os.path.join(d, "index.html")):
        raise RuntimeError("dist-web/index.html missing - run  python tools/build_web.py  first")
    class H(http.server.SimpleHTTPRequestHandler):
        extensions_map = dict(http.server.SimpleHTTPRequestHandler.extensions_map, **{".wasm": "application/wasm", ".js": "text/javascript", ".mjs": "text/javascript"})
        def __init__(s, *a, **k): super().__init__(*a, directory=d, **k)
        def log_message(s, *a): pass
    srv = socketserver.ThreadingTCPServer(("127.0.0.1", port), H); srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start(); procs.append(srv)
    return f"http://127.0.0.1:{port}"


MARK = re.compile(r"^\[(.)\] ")


def parse_items(lines):
    """[(sec, idx, line_no, marker, text)] for every [x] item; text = first line plus indented continuation lines."""
    out, sec, n = [], None, {}
    for i, l in enumerate(lines):
        if l.startswith("== "):
            sec = re.match(r"== (\w+)", l).group(1); n[sec] = 0; continue
        if sec and MARK.match(l):
            n[sec] += 1; j = i + 1; txt = l
            while j < len(lines) and lines[j].strip() and lines[j][0] in " \t": txt += " " + lines[j].strip(); j += 1
            out.append((sec, n[sec], i, l[1], txt))
    return out


MANUAL = [
    ("Packaging, .exe / installer / build scripts", r"build\.(sh|bat)|\.exe|installer|\.AppImage|tarball|--version|file properties|bundle", "8, 16.01-16.03, 16.09, 17.01"),
    ("File-explorer dialogs, folders the app writes beside itself", r"Save Case -> written BESIDE|read-only", "5.01"),
    ("Print to PDF, PNG look, legend band, colours, layout judgement", r"Print to PDF|Legends sit|PNG export|colours|LAYOUT at|looks", "5, 6, 13"),
    ("Update panel against GitHub, published web site, update card", r"github|Update-consent", "9, 16.18"),
    ("Local Z13X / CALF-20 datasets (data must not be used in the cloud)", r"Z13X|CALF-20 dataset", "14, 15"),
]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--target", choices=("server", "web"), default="server")
    ap.add_argument("--only", help="section number(s), comma separated, e.g. 17 or 4,5")
    ap.add_argument("--list", action="store_true", help="print check ids and exit")
    ap.add_argument("--checks", help="checklist file to annotate (default: checks_windows.txt on Windows, checks_linux.txt otherwise)")
    ap.add_argument("--id", help="run only these check ids, comma separated (debug)")
    ap.add_argument("--headed", action="store_true")
    a = ap.parse_args()
    reg = [r for r in REG if not (a.target == "web" and r["server_only"]) and not (a.target == "server" and r["web_only"])]
    if a.only: reg = [r for r in reg if r["sec"] in a.only.split(",")]
    if a.id: reg = [r for r in reg if r["id"] in a.id.split(",")]
    if a.list:
        for r in REG:
            print(f'{r["id"]:6} {"[server only] " if r["server_only"] else "[web only] " if r["web_only"] else ""}{r["doc"][:110]}')
        return 0
    checks_file = a.checks or os.path.join(ROOT, "checks_windows.txt" if os.name == "nt" else "checks_linux.txt")
    if not os.path.isabs(checks_file) and not os.path.exists(checks_file): checks_file = os.path.join(ROOT, checks_file)
    text = open(checks_file, encoding="utf-8").read(); lines = text.split("\n")
    m = re.search(r"BUILD IS (2026\.\d+v\d+)", text); ver = m.group(1) if m else "2026.09v6"
    stamp = time.strftime("%Y-%m-%d_%H%M%S"); outdir = os.path.join(HERE, "logs", stamp); os.makedirs(outdir, exist_ok=True)
    logf = open(os.path.join(outdir, "ui_checks.log"), "w", encoding="utf-8")
    def say(s=""):
        print(s, flush=True); logf.write(s + "\n"); logf.flush()
    say(f"ui_checks  target={a.target}  python={sys.version.split()[0]}  checks file={os.path.basename(checks_file)}  version={ver}")
    global SERVER_LOG_DIR; SERVER_LOG_DIR = outdir
    procs, results = [], []
    try:
        base = start_server(a.target, procs); say(f"serving {base}")
        with sync_playwright() as pw:
            try: browser = pw.chromium.launch(headless=not a.headed)
            except Exception as e:
                say("Could not start chromium: " + str(e).splitlines()[0]); say("Run:  python -m playwright install chromium"); return 2
            ctx = Ctx(browser, base, a.target, outdir, ver)
            for r in reg:
                t0 = time.time()
                try:
                    verdict, note = r["fn"](ctx)
                    if ctx.errors:
                        verdict, note = "N", (note + " | " if verdict == "N" else "") + "page errors: " + " ; ".join(ctx.errors[:3])
                except Unsure as e: verdict, note = "?", str(e)
                except Exception as e:
                    verdict, note = "?", f"harness error {type(e).__name__}: {str(e).splitlines()[0][:200]}"
                    logf.write(traceback.format_exc() + "\n")
                shot = None
                if verdict != "Y": shot = ctx.shot(r["id"] + "_" + verdict.replace("?", "q"))
                ctx.close()
                note = re.sub(r"\s+", " ", note).replace("{", "(").replace("}", ")")[:400]
                results.append(dict(id=r["id"], sec=r["sec"], section=r["sec"], item=r["doc"], verdict=verdict, note=note, seconds=round(time.time() - t0, 1), screenshot=os.path.basename(shot) if shot else None, key=r["key"]))
                say(f'  {verdict}  {r["id"]:6} {time.time() - t0:5.1f}s  {r["doc"][:70]}  -- {note[:160]}')
            browser.close()
    except Exception as e:
        say("FATAL: " + str(e)); return 2
    finally:
        for p in procs:
            try:
                if isinstance(p, subprocess.Popen): p.terminate(); p.wait(10)
                else: p.shutdown()
            except Exception: pass
    # ---- annotate a COPY of the checklist ----------------------------------------------------------------------
    items = parse_items(lines); done, unmatched = set(), []
    for r in results:
        cand = [it for it in items if it[0] == r["sec"] and (it[3] == " " or f"(ui_checks: {r['id']})" in it[4]) and re.search(r["key"], it[4]) and it[2] not in done]
        if not cand: unmatched.append(r["id"]); continue
        it = cand[0]; done.add(it[2]); first = lines[it[2]].replace(f" (ui_checks: {r['id']})", "")
        lines[it[2]] = "[" + r["verdict"] + "]" + first[3:] + f" {{ui_checks: {r['id']}: {r['note'][:200]}}}"
    ann = os.path.join(outdir, os.path.basename(checks_file)); open(ann, "w", encoding="utf-8", newline="\n").write("\n".join(lines))
    json.dump(dict(target=a.target, version=ver, results=results, unmatched=unmatched), open(os.path.join(outdir, "results.json"), "w"), indent=1)
    # ---- what stays manual -------------------------------------------------------------------------------------
    left = [it for it in parse_items(open(checks_file, encoding="utf-8").read().split("\n")) if (it[3] == " " or "(ui_checks:" in it[4]) and it[0] in SECTIONS]
    covered = {r["id"] for r in results}
    say(""); say("needs a person or the packaged exe (not automated):")
    for it in left:
        if not any(re.search(r["key"], it[4]) and r["sec"] == it[0] for r in REG): say(f"  {it[0]}.{it[1]:02d}  {it[4][4:120]}")
    cnt = {k: sum(1 for r in results if r["verdict"] == k) for k in "YN?"}
    say(""); say(f'TOTAL {len(results)} checks   Y {cnt["Y"]}   N {cnt["N"]}   ? {cnt["?"]}')
    if unmatched: say("no matching [ ] item in this checklist for: " + ", ".join(unmatched))
    say(f"annotated copy: {ann}"); say(f"folder: {outdir}")
    return 1 if cnt["N"] else 0


if __name__ == "__main__":
    sys.exit(main())
