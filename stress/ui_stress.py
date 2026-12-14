import os, sys, re, time, json, argparse, traceback
import multiprocessing as mp
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import common
from common import Logger, QLog, Progress, start_target, start_server, server_alive, default_workers, redirect_std, say
a = url = br = LOG = None; SHOTDIR = ''; CASES = []
SETNUM = "([id,v])=>{const e=document.getElementById(id);if(!e)throw new Error('no #'+id);e.value=v;e.dispatchEvent(new Event('input',{bubbles:true}));e.dispatchEvent(new Event('change',{bubbles:true}))}"
GATHER = """()=>{const sd=(typeof simData!=='undefined')?simData:null;if(!sd)return {null:true,pre:(typeof validateInputs==='function'?validateInputs():null)};
const o=sd.out||{},m=sd.meta||{};const cl=mb=>{if(!mb)return null;try{return typeof mbClosurePct==='function'?mbClosurePct(mb):mb.err_pct}catch(e){return mb.err_pct}};
const bad=[];for(const k of ['time','y1out','y2out','Tout','T50','T25','T75'])if(o[k]&&Array.from(o[k]).some(x=>!Number.isFinite(x)))bad.push(k);
const y=Array.from(o.y1out||[]),T=[].concat(...['Tout','T50','T25','T75'].map(k=>Array.from(o[k]||[])));
let re=null;try{re=runEndTime(sd)}catch(e){re={err:String(e)}}
const tl=document.getElementById('v5Tiles');
return {null:false,mode:m.mode,yF:m.y_Feed,bt1:m.bt1,mb1:cl(m.mb1),mb2:cl(m.mb2),solver:m.solver||null,bad,ymin:Math.min(...y),ymax:Math.max(...y),Tmin:Math.min(...T),Tmax:Math.max(...T),n:y.length,re,tiles:tl?tl.innerText:null,
logs:(typeof logHistory!=='undefined'?logHistory:[]).filter(l=>l.cls==='err'||l.cls==='warn').map(l=>[l.cls,String(l.msg).slice(0,200)])}}"""
def newpage(errs):
    pg = br.new_context(viewport={'width': 1366, 'height': 900}).new_page()
    pg.on('pageerror', lambda e: errs.append('pageerror: ' + str(e)))
    pg.on('console', lambda m: errs.append('console: ' + m.text) if m.type == 'error' else None)
    pg.goto(url); pg.wait_for_timeout(2500); pg.evaluate("m=>setUiMode(m,true)", a.mode); pg.wait_for_timeout(200); return pg
def setnum(pg, id, v): pg.evaluate(SETNUM, [id, str(v)])
def step(pg, n): pg.evaluate(f"v5GoStep({n})"); pg.wait_for_timeout(120)
def preset(pg, v): step(pg, 0); pg.select_option('#presetSel', v); pg.wait_for_timeout(300)
def simmode(pg, m): step(pg, 0); pg.select_option('#simMode', m)
def shot(pg, name):
    try: pg.screenshot(path=os.path.join(SHOTDIR, 'shots', re.sub(r'[^\w.-]', '_', name) + '.png'))
    except Exception: pass
def run_sim(pg, timeout=600):
    pg.evaluate("window.__done=false; runSimulation().then(()=>window.__done=true)"); t0 = time.time()
    while time.time() - t0 < timeout:
        if pg.evaluate("window.__done"): return True
        pg.wait_for_timeout(300)
    pg.evaluate("cancelSimulation()"); return False
def assess(pg, errs, name, expect_block=False, auto=None):
    st, d = 'PASS', {}
    def F(k, v): nonlocal st; st = 'FAIL'; d[k] = v
    def W(k, v): nonlocal st; st = 'WARN' if st == 'PASS' else st; d[k] = v
    g = pg.evaluate(GATHER)
    if g['null']:
        if not expect_block: F('simData', 'null (no result); preflight=%s' % g.get('pre'))
    else:
        if expect_block: F('blocked', 'simData present but case expected preflight block')
        d.update({k: g[k] for k in ('mode', 'yF', 'bt1', 'mb1', 'mb2', 'n')})
        if g['bad']: F('nonfinite', g['bad'])
        for k in ('mb1', 'mb2'):
            v = g[k]
            if v is None: W(k, 'missing')
            elif abs(v) > 5: F(k + '_closure', v)
            elif abs(v) > 1: W(k + '_closure', v)
        s = g['solver'] or {}
        if s.get('fallback'): W('solver_fallback', s.get('label'))
        if auto is None: auto = a.mode == 'basic' or pg.evaluate("!!(document.getElementById('chkAutoTrun')||{}).checked")
        if auto and g['re'] and g['re'].get('done') is False: W('not_complete', g['re'])
        if g['ymin'] < -1e-4 or g['ymax'] > 1 + 1e-4: F('y1_range', [g['ymin'], g['ymax']])
        if g['Tmin'] < -100 or g['Tmax'] > 400: F('T_range', [g['Tmin'], g['Tmax']])
        t = g['tiles']
        if not t or not t.strip() or 'NaN' in t or 'undefined' in t: F('tiles', (t or '')[:200])
        d['solver'] = s.get('used')
        el = [x[1] for x in g['logs'] if x[0] == 'err']
        if el: F('log_err', el)
        wl = [x[1] for x in g['logs'] if x[0] == 'warn']
        if wl: d['log_warn'] = wl
    if errs: F('js_errors', errs[:5])
    if st != 'PASS': shot(pg, name)
    return st, d
def add(name, fn):
    if a.only and a.only not in name: return
    CASES.append((name, fn))
def case(name, setup, expect_block=False, auto=None, post=None):
    if a.only and a.only not in name: return
    def fn():
        errs = []; pg = newpage(errs)
        try:
            setup(pg)
            if expect_block:
                pg.evaluate("window.__sd0=(typeof simData!=='undefined'?simData:null)")
                pre = pg.evaluate("validateInputs()"); ok = pg.evaluate("window.__done=false; runSimulation().then(()=>window.__done=true); true"); pg.wait_for_timeout(1500)
                if pg.evaluate("window.__done===false"): pg.wait_for_timeout(3000)
                same = pg.evaluate("(typeof simData!=='undefined'?simData:null)===window.__sd0")
                st, d = assess(pg, errs, name, True) if same else ('FAIL', {'blocked': 'simData changed'})
                d['pre'] = pre
                if not pre: st, d['preflight'] = 'FAIL', 'validateInputs() empty - not blocked'
                if st != 'PASS': shot(pg, name)
                return st, d
            if not run_sim(pg): return 'FAIL', {'timeout': 600}
            st, d = assess(pg, errs, name, auto=auto)
            if post: st2, d2 = post(pg, st, d); st, d = st2, d2
            return st, d
        finally:
            try: pg.context.close()
            except Exception: pass
    CASES.append((name, fn))
def uicase(name, fn):
    if a.only and a.only not in name: return
    def w():
        errs = []; pg = newpage(errs)
        try:
            d = fn(pg) or {}
            if errs: shot(pg, name); return 'FAIL', dict(d, js_errors=errs[:5])
            return ('FAIL', d) if d.get('fail') else ('PASS', d)
        finally: pg.context.close()
    CASES.append((name, w))

def discover(args, u):
    """One throw-away browser in the parent: preset / model / dispersion / checkbox lists the case list is built from."""
    from playwright.sync_api import sync_playwright
    global a, url, br
    a, url = args, u; pw = sync_playwright().start(); br = pw.chromium.launch(headless=True); disc = {}
    try:
        try: p0 = newpage([]); disc['presets'] = p0.evaluate("Array.from(document.querySelectorAll('#presetSel option')).map(o=>o.value)"); p0.context.close()
        except Exception as e: disc['presets'] = ['zeolite13x_co2n2']; disc['preset_err'] = str(e)
        disc.update(models=[], disp=[], inert=[])
        if args.mode == 'advanced' and not args.quick:
            p0 = newpage([]); step(p0, 1); p0.evaluate("setIsothermMode('IAST',null)"); p0.wait_for_timeout(300); disc['models'] = p0.evaluate("Array.from(document.querySelectorAll('#modelSel1 option')).map(o=>o.value)"); p0.context.close()
            p0 = newpage([]); step(p0, 4); disc['disp'] = p0.evaluate("Array.from(document.querySelectorAll('[onclick*=\"setDispModel(\"]')).map(e=>(e.getAttribute('onclick').match(/setDispModel\\(['\"]([^'\"]+)/)||[])[1]).filter(Boolean)"); p0.context.close()
            p0 = newpage([]); disc['inert'] = p0.evaluate("Array.from(document.querySelectorAll('input[type=checkbox]')).map(e=>e.id).filter(i=>/Inertial|Ergun/.test(i))"); p0.context.close()
    finally:
        br.close(); pw.stop()
    return disc

def build_cases(disc):
    del CASES[:]
    PRESETS = disc['presets']
    def common_setup(p=None, m='ads', th=None, nums=None, pre=None):
        def s(pg):
            if p: preset(pg, p)
            if m: simmode(pg, m)
            if th: pg.evaluate("t=>setThermalMode(t)", th)
            for k, v in (nums or {}).items(): setnum(pg, k, v)
            if pre: pre(pg)
        return s
    def mtc_const(k):
        def s(pg):
            step(pg, 4); pg.evaluate("document.querySelector('.mtc-tab[data-mode=constant]').click()"); pg.wait_for_timeout(200)
            pg.evaluate("document.getElementById('chkSameK').checked=true; onSameKChange()"); setnum(pg, 'kLDF1', k); pg.evaluate("onKLDF1Input()")
        return s
    def chain(*f):
        return lambda pg: [x(pg) for x in f]
    def gas2(g): return lambda pg: (step(pg, 0), pg.evaluate("g=>{const s=document.getElementById('gas2');s.value=g;onGasChange('gas2')}", g))
    def scale(id, f): return lambda pg: setnum(pg, id, float(pg.evaluate("id=>document.getElementById(id).value", id)) * f)
    real = [p for p in PRESETS if p != 'custom']
    THS = ['nonisothermal', 'adiabatic', 'isothermal']
    if a.mode == 'basic':
        P_ = real[:1] if a.quick else real
        for p in P_:
            for m in ('ads', 'des'):
                for th in (THS[:1] if a.quick else THS):
                    case(f'basic/{p}/{m}/{th}', common_setup(p, m, th))
        if not a.quick:
            first = real[0]; calf = next((p for p in real if 'calf20' in p), first)
            for p in (first, calf):
                for m in ('ads', 'des'):
                    for k in (0.005, 0.05, 1.0): case(f'basic/constk{k}/{p}/{m}', common_setup(p, m, None, None, mtc_const(k)))
            for m in ('ads', 'des'): case(f'basic/he/{first}/{m}', common_setup(first, m, None, None, gas2('He')))
            for v in (0.01, 0.5, 1.0): case(f'basic/y_Feed{v}', common_setup(first, 'ads', None, {'y_Feed': v}))
            for v in (0.3, 5, 10): case(f'basic/P_Feed{v}', common_setup(first, 'ads', None, {'P_Feed': v}))
            for v in (0, 80): case(f'basic/T_Feed{v}', common_setup(first, 'ads', None, {'T_Feed': v}))
            for f in (0.25, 4): case(f'basic/L_columnx{f}', common_setup(first, 'ads', None, None, scale('L_column', f)))
            case('basic/flowx2', common_setup(first, 'ads', None, None, scale('Q_Feed', 2)))
        def ui_hidden(pg):
            step(pg, 5); d = pg.evaluate("()=>{const e=document.getElementById('t_run').closest('.field');const n=document.getElementById('autoTrunNote');return {hid:e.offsetParent===null,note:!!(n&&n.offsetParent)}}")
            d['fail'] = not (d['hid'] and d['note']); return d
        uicase('ui/trun_hidden_note_visible', ui_hidden)
        def ui_chk(pg):
            r = {}
            for n in range(6):
                step(pg, n)
                if re.search(r'Run length\s*automatic', pg.evaluate("document.body.innerText"), re.I): r['found_at_step'] = n; break
            r['fail'] = 'found_at_step' not in r; return r
        uicase('ui/checks_run_length_automatic', ui_chk)
        def ui_adv(pg):
            v = pg.evaluate("Array.from(document.querySelectorAll('[data-adv]')).filter(e=>e.offsetParent!==null&&!e.classList.contains('active')&&!e.classList.contains('on')).map(e=>(e.id||e.tagName)+':'+e.className).slice(0,10)")
            return {'visible_adv': v, 'fail': bool(v)}
        uicase('ui/no_adv_visible', ui_adv)
        def ui_round(pg):
            ids = ['y_Feed', 'T_Feed', 'P_Feed', 'L_column', 'epsilon']; step(pg, 2); [setnum(pg, i, v) for i, v in zip(ids, [0.33, 41, 1.7, 0.2, 0.41])]
            rd = lambda: pg.evaluate("ids=>ids.map(i=>document.getElementById(i).value)", ids); b = rd()
            pg.evaluate("setUiMode('advanced',true)"); pg.wait_for_timeout(300); pg.evaluate("setUiMode('basic',true)"); pg.wait_for_timeout(300)
            e = rd(); return {'before': b, 'after': e, 'fail': b != e}
        uicase('ui/mode_roundtrip_keeps_values', ui_round)
        def ui_steps(pg):
            for n in range(6): step(pg, n); pg.wait_for_timeout(200)
            return {}
        uicase('ui/steps_render', ui_steps)
    else:
        base = real[0] if a.quick else next((p for p in real if '13x' in p.lower() and 'haghpanah' not in p), real[0])
        TH = 'nonisothermal'
        if a.quick:
            case('adv/quick_default', common_setup(base, 'ads', TH))
        else:
            def models(pg):
                step(pg, 1); return pg.evaluate("Array.from(document.querySelectorAll('#modelSel1 option')).map(o=>o.value)")
            MODELS = disc['models']
            for mo in MODELS:
                def setup(pg, mo=mo):
                    preset(pg, base); simmode(pg, 'ads'); step(pg, 1); pg.evaluate("setIsothermMode('IAST',null)"); pg.select_option('#modelSel1', mo); pg.evaluate("onModelChange(1)")
                    pre = pg.evaluate("validateInputs()")
                    if pre: raise SkipModel(pre)
                def post(pg, st, d): return st, d
                if a.only and a.only not in f'adv/isotherm/{mo}': continue
                def fn(mo=mo, setup=setup):
                    errs = []; pg = newpage(errs)
                    try:
                        try: setup(pg)
                        except SkipModel as e: return 'WARN', {'skipped_by_preflight': e.args[0]}
                        if not run_sim(pg): return 'FAIL', {'timeout': 600}
                        return assess(pg, errs, f'adv/isotherm/{mo}')
                    finally: pg.context.close()
                class SkipModel(Exception): pass
                add(f'adv/isotherm/{mo}', fn)
            for im in ('IAST', 'competitive'): case(f'adv/mix/{im}', common_setup(base, 'ads', TH, None, lambda pg, im=im: (step(pg, 1), pg.evaluate("m=>setIsothermMode(m,null)", im))))
            for hm in ('auto', 'const', 'linearQ', 'isosteric'): case(f'adv/heat/{hm}', common_setup(base, 'ads', TH, None, lambda pg, hm=hm: (step(pg, 1), pg.evaluate("m=>setHeatMode(1,m)", hm))))
            def mtc(mt):
                def s(pg):
                    step(pg, 4); pg.evaluate("m=>document.querySelector('.mtc-tab[data-mode='+m+']').click()", mt); pg.wait_for_timeout(200)
                    pg.evaluate("['chkMicro','chkKnudsen'].forEach(i=>{const e=document.getElementById(i);if(e&&!e.checked&&e.offsetParent!==null)e.click()})")
                return s
            for mt in ('macropore', 'film', 'micropore', 'combined', 'constant'): case(f'adv/mtc/{mt}', common_setup(base, 'ads', TH, None, mtc(mt)))
            DISP = disc['disp']
            for dk in dict.fromkeys(DISP): case(f'adv/disp/{dk}', common_setup(base, 'ads', TH, None, lambda pg, dk=dk: (step(pg, 2), pg.evaluate("k=>setDispModel(k)", dk))))
            for n in (10, 30, 60, 100): case(f'adv/N_grid{n}', common_setup(base, 'ads', TH, {'N_grid': n}))
            def manual(pg):
                preset(pg, base); simmode(pg, 'ads'); step(pg, 5); pg.evaluate("const c=document.getElementById('chkAutoTrun');if(c){c.checked=false;autoTrunSync()}")
            def post_short(pg, st, d): return st, d
            def short_case():
                errs = []; pg = newpage(errs)
                try:
                    preset(pg, base); simmode(pg, 'ads'); run_sim(pg); bt1 = pg.evaluate("simData.meta.bt1")
                    pg.evaluate("const c=document.getElementById('chkAutoTrun');if(c){c.checked=false;autoTrunSync()}"); setnum(pg, 't_run', 0.5 * bt1)
                    run_sim(pg); st, d = assess(pg, errs, 'adv/trun_short', auto=False); d['bt1'] = bt1; return st, d
                finally: pg.context.close()
            if not a.only or a.only in 'adv/trun_short': add('adv/trun_short', short_case)
            case('adv/auto_trun_ticked', common_setup(base, 'ads', TH, None, lambda pg: (step(pg, 5), pg.evaluate("const c=document.getElementById('chkAutoTrun');if(c){c.checked=true;autoTrunSync()}"))), auto=True)
            case('adv/thermal_insulated', common_setup(base, 'ads', 'insulated'))
            case('adv/h_in0', common_setup(base, 'ads', TH, {'h_in': 0})); case('adv/h_out0', common_setup(base, 'ads', TH, {'h_out': 0}))
            INERT = disc['inert']
            for cid in INERT: case(f'adv/ergun/{cid}', common_setup(base, 'ads', TH, None, lambda pg, cid=cid: pg.evaluate("i=>{const e=document.getElementById(i);e.checked=!e.checked;e.dispatchEvent(new Event('change',{bubbles:true}))}", cid)))
            for nm, k, v in [('epsilon0', 'epsilon', 0), ('epsilon1.2', 'epsilon', 1.2), ('y_Feed-0.1', 'y_Feed', -0.1), ('y_Feed1.5', 'y_Feed', 1.5), ('P_Feed0', 'P_Feed', 0), ('N_grid3', 'N_grid', 3), ('L_column-1', 'L_column', -1), ('empty_field', 'L_column', '')]:
                case(f'adv/invalid/{nm}', common_setup(base, 'ads', TH, {k: v}), expect_block=True)
            def cancel():
                errs = []; pg = newpage(errs)
                try:
                    preset(pg, base); simmode(pg, 'des'); step(pg, 5); pg.evaluate("const c=document.getElementById('chkAutoTrun');if(c){c.checked=false;autoTrunSync()}"); setnum(pg, 't_run', 1e6)
                    pg.evaluate("window.__done=false; runSimulation().then(()=>window.__done=true)"); pg.wait_for_timeout(1000); pg.evaluate("cancelSimulation()")
                    for _ in range(100):
                        if pg.evaluate("window.__done"): break
                        pg.wait_for_timeout(300)
                    vis = pg.evaluate("(document.getElementById('runBtn')||{}).offsetParent!==null"); d = {'run_btn_visible': vis, 'js_errors': errs[:5]}
                    if not vis or errs: shot(pg, 'adv/cancel'); return 'FAIL', d
                    return 'PASS', d
                finally: pg.context.close()
            if not a.only or a.only in 'adv/cancel': add('adv/cancel', cancel)
            hp = next((p for p in real if 'haghpanah' in p), None)
            if hp: case('adv/validation/' + hp, common_setup(hp, 'ads', None))
    base13 = next((p for p in real if p.startswith('zeolite13x')), real[0])
    carbon = next((p for p in real if 'csac' in p or 'carbon' in p), None)
    fast = lambda m='ads', p=None, pre=None: common_setup(p or base13, m, None, {'N_grid': 30}, pre)
    def runchk(name, setup, chk, auto=None):
        def fn():
            errs = []; pg = newpage(errs)
            try:
                setup(pg)
                if not run_sim(pg): return 'FAIL', {'timeout': 600}
                st, d = assess(pg, errs, name, auto=auto); bad = chk(pg, d) or []
                if bad: st = 'FAIL'; d['failed'] = bad
                if errs and 'js_errors' not in d: st = 'FAIL'; d['js_errors'] = errs[:5]
                if st != 'PASS': shot(pg, name)
                return st, d
            finally: pg.context.close()
        add(name, fn)
    WALK = """()=>{const s=V5_TOUR[v5TI],el=document.querySelector(s.sel),r=el?el.getBoundingClientRect():null,b=document.querySelector('#v5TourPop .btn.primary');return {i:v5TI,sel:s.sel,ok:!!r&&r.width>0&&r.height>0,btn:b?b.textContent.trim():null}}"""
    def walk(pg):
        pg.evaluate("startTour()"); pg.wait_for_timeout(250); seen = []; bad = []
        for _ in range(40):
            w = pg.evaluate(WALK); seen.append(w['i'])
            if not w['ok']: bad.append(w['sel'])
            if w['btn'] == 'Finish': break
            pg.evaluate("v5TourGo(1)"); pg.wait_for_timeout(120)
        pg.evaluate("endTour()"); return len(seen), bad
    def tour_case():
        errs = []; pg = newpage(errs)
        try:
            exp = (17, 19) if a.mode == 'basic' else (18, 20); d = {}; f = []
            n0, b0 = walk(pg); d['steps_before_run'] = n0
            if n0 != exp[0]: f.append('steps before run %d != %d' % (n0, exp[0]))
            if b0: f.append('zero-size targets before run: %s' % b0)
            fast()(pg)
            if not run_sim(pg): return 'FAIL', {'timeout': 600}
            n1, b1 = walk(pg); d['steps_after_run'] = n1
            if n1 != exp[1]: f.append('steps after run %d != %d' % (n1, exp[1]))
            if b1: f.append('zero-size targets after run: %s' % b1)
            if pg.evaluate("v5TI") != -1: f.append('tour still active after endTour()')
            if errs: f.append('js_errors'); d['js_errors'] = errs[:5]
            if f: d['failed'] = f; shot(pg, 'new/tour'); return 'FAIL', d
            return 'PASS', d
        finally: pg.context.close()
    add('new/tour', tour_case)
    HOOK = "()=>{if(!window.__hook){window.__hook=1;const o=TP.mount;TP.mount=function(id){if(id==='chartYout')window.__cnt=chartSpecs[id].data.datasets[0].data.length;return o.apply(this,arguments)}}}"
    def timeplay(pg, d):
        f = []; pg.evaluate("v5Go('results')"); pg.wait_for_timeout(400); pg.evaluate(HOOK)
        pg.evaluate("window.mountChart('chartYout')"); full = pg.evaluate("window.__cnt"); d['points_full'] = full
        mx = pg.evaluate("parseFloat(document.querySelector('#timePlay input[type=range]').max)")
        pg.evaluate("([v])=>{const e=document.querySelector('#timePlay input[type=range]');e.value=v;e.dispatchEvent(new Event('input',{bubbles:true}))}", [0.3 * mx])
        pg.wait_for_timeout(400); cut = pg.evaluate("window.__cnt"); d['points_30pct'] = cut
        if not (isinstance(full, (int, float)) and isinstance(cut, (int, float)) and cut < full): f.append('points did not drop: %s -> %s' % (full, cut))
        ro = pg.evaluate("document.querySelector('#timePlay').innerText"); d['readout'] = ro[:80]
        m = re.search(r't = ([\d.]+) s', ro)
        if 't = ' not in ro or not m: f.append('readout has no "t = "')
        elif abs(float(m.group(1)) - 0.3 * mx) > 0.02 * mx + 1: f.append('readout t %s vs %.0f' % (m.group(1), 0.3 * mx))
        t0 = pg.evaluate("TP.t"); pg.click('#tpPlay'); pg.wait_for_timeout(1500); t1 = pg.evaluate("TP.t"); d['t_play'] = [round(t0, 1), round(t1, 1)]
        if not t1 > t0: f.append('Play did not advance t')
        if pg.evaluate("TP.playing"): pg.click('#tpPlay')
        pg.click('#tpReset'); pg.wait_for_timeout(400)
        if abs(pg.evaluate("TP.t") - mx) > 1e-6 * mx + 1e-9 or pg.evaluate("window.__cnt") != full: f.append('Reset did not restore (t=%s points=%s)' % (pg.evaluate("TP.t"), pg.evaluate("window.__cnt")))
        return f
    runchk('new/timeplay', fast(), timeplay)
    def xview(pg, d):
        pg.evaluate("v5Go('results')"); note = "document.getElementById('chartXViewNote').textContent"
        pg.evaluate("setChartXView('front')"); pg.wait_for_timeout(300); n1 = pg.evaluate(note); x1 = pg.evaluate("window.chartXMax")
        pg.evaluate("setChartXView('full')"); pg.wait_for_timeout(300); n2 = pg.evaluate(note); x2 = pg.evaluate("window.chartXMax")
        d['front'] = n1; d['full'] = n2
        return [] if n1 != n2 and n1 and n2 else ['#chartXViewNote did not change: %r / %r' % (n1, n2)]
    autot = lambda pg: (step(pg, 5), pg.evaluate("setThermalMode('nonisothermal',true);const c=document.getElementById('chkAutoTrun');if(c&&!c.checked){c.checked=true;autoTrunSync()}"))   # Basic starts isothermal: its run ends right after the front
    runchk('new/chart_view', fast(pre=autot), xview)   # the front window only exists when the run outlasts the front (automatic run length)
    def summary(pg, d):
        f = []; ads = pg.evaluate("simData.meta.mode==='ads'")
        h = pg.evaluate("buildSummaryHtml(gatherReport(), simData.meta, simData.out, simData.meta.mode==='ads'?'Adsorption':'Desorption')")
        if 'Summary' not in h: f.append('no "Summary"')
        if 'NaN' in h or 'undefined' in h: f.append('NaN/undefined in summary')
        tile = pg.evaluate("parseFloat((document.querySelector('#v5Tiles .big')||{}).innerText)")
        m = re.search(r'(?:Breakthrough|Bed clearing) time, t5</td><td>([^<]+?) s</td>', h)
        d['tile_t5'] = tile; d['summary_t5'] = m.group(1) if m else None
        if not m: f.append('t5 row missing')
        else:
            v = float(m.group(1)); tol = max(1.0, 0.005 * v) if 'e' in m.group(1) else 1.0
            if not abs(v - tile) <= tol: f.append('summary t5 %s vs tile %s' % (v, tile))
        return f
    runchk('new/report_summary_des13x', fast('des'), summary)
    if a.mode == 'basic':
        def blogs(pg, d):
            f = []; pg.evaluate("v5Tab('logs')"); pg.wait_for_timeout(300)
            n = pg.evaluate("document.querySelectorAll('#logsFullList .logline').length"); d['lines_basic'] = n
            if n > 12: f.append('%d log lines in basic (> 12)' % n)
            if pg.evaluate("(()=>{const e=document.getElementById('advLogCard');return !!e&&e.offsetParent!==null})()"): f.append('#advLogCard visible')
            pg.evaluate("()=>{const c=document.getElementById('chkLogAll');c.checked=true;c.dispatchEvent(new Event('change',{bubbles:true}))}"); pg.wait_for_timeout(300)
            m = pg.evaluate("document.querySelectorAll('#logsFullList .logline').length"); d['lines_all'] = m
            if m <= n: f.append('show-all did not add lines (%d -> %d)' % (n, m))
            return f
        runchk('new/basic_logs', fast(), blogs)
        def gaswarn():
            def fn(pg):
                preset(pg, base13); step(pg, 0)
                pg.evaluate("g=>{const s=document.getElementById('gas1');s.value=g;onGasChange('gas1')}", 'CH4')
                W = "()=>{v5Checks();return V5_FLAGS.steps.flatMap(s=>s.warn.map(w=>w.msg)).filter(m=>m.includes('isotherm parameters are still'))}"
                w1 = pg.evaluate(W); d = {'warn_after_gas_change': w1}
                if not w1: d['fail'] = True; d['why'] = 'no "isotherm parameters are still" warning'; return d
                step(pg, 1)
                r = pg.evaluate("()=>{const e=document.querySelector('input[id^=p1_]');if(!e)return null;e.value=String(parseFloat(e.value||'1')*1.01);e.dispatchEvent(new Event('input',{bubbles:true}));e.dispatchEvent(new Event('change',{bubbles:true}));return e.id}")
                d['edited'] = r; w2 = pg.evaluate(W); d['warn_after_edit'] = w2
                if r is None or w2: d['fail'] = True
                return d
            uicase('new/gas_warning', fn)
        gaswarn()
    def stale():
        errs = []; pg = newpage(errs)
        try:
            fast()(pg)
            if not run_sim(pg): return 'FAIL', {'timeout': 600}
            vis = "(()=>{const b=document.getElementById('v5StaleBanner');return !!b&&!b.hidden})()"
            d = {'banner_before': pg.evaluate(vis)}; f = []
            if d['banner_before']: f.append('banner visible right after run')
            T = float(pg.evaluate("document.getElementById('T_Feed').value")); setnum(pg, 'T_Feed', T + 5); pg.wait_for_timeout(300)
            d['banner_after_edit'] = pg.evaluate(vis); d['report_results_null'] = pg.evaluate("gatherReport().results===null")
            if not d['banner_after_edit']: f.append('stale banner not shown after edit')
            if not d['report_results_null']: f.append('gatherReport().results not null while stale')
            if not run_sim(pg): return 'FAIL', {'timeout': 600}
            d['banner_after_rerun'] = pg.evaluate(vis)
            if d['banner_after_rerun']: f.append('banner still visible after rerun')
            if errs: f.append('js_errors'); d['js_errors'] = errs[:5]
            if f: d['failed'] = f; shot(pg, 'new/stale_results'); return 'FAIL', d
            return 'PASS', d
        finally: pg.context.close()
    add('new/stale_results', stale)
    if a.mode == 'advanced':
        if carbon:
            def molar(pg, d):
                bc = pg.evaluate("simData.meta.inletBC"); d['inletBC'] = bc
                return [] if bc == 'molar' else ['meta.inletBC=%r, expected molar' % bc]
            runchk('new/molar_inlet_' + carbon, common_setup(carbon, 'ads', None, None, lambda pg: pg.evaluate("setInletBC('molar')")), molar)
        def autorun(pg, d):
            r = pg.evaluate("runEndTime(simData)"); d['runEndTime'] = r
            return [] if r.get('done') is True else ['runEndTime.done is not true: %s' % r]
        runchk('new/auto_run_length_des13x', common_setup(base13, 'des', None, None, lambda pg: (step(pg, 5), pg.evaluate("const c=document.getElementById('chkAutoTrun');if(c){c.checked=true;autoTrunSync()}"))), autorun, auto=True)

def worker_main(k, argd, disc, shared_url, logdir, taskq, resq):
    global a, url, br, LOG, SHOTDIR
    redirect_std(os.path.join(logdir, 'worker_%d.log' % k))
    a = argparse.Namespace(**argd); LOG = QLog(resq, k, logdir); SHOTDIR = logdir
    try:
        from playwright.sync_api import sync_playwright
        url = shared_url or start_server(LOG, 'server_w%d.log' % k, 8600 + 50 * (k + 1))
        build_cases(disc); fns = dict(CASES)
        pw = sync_playwright().start(); br = pw.chromium.launch(headless=not a.headed)
    except BaseException:
        resq.put(('fatal', k, traceback.format_exc())); common._killall(); return
    while True:
        name = taskq.get()
        if name is None: break
        resq.put(('start', k, name)); t0 = time.time()
        if not shared_url and not server_alive(url):
            LOG.log('server not answering before', name, '- starting a new one')
            try: url = start_server(LOG, 'server_w%d.log' % k, 8600 + 50 * (k + 1))
            except Exception: resq.put(('done', k, name, 'FAIL', {'server_restart': traceback.format_exc()}, time.time() - t0)); continue
        try:
            out = fns[name](); st, d = out if isinstance(out, tuple) else ('PASS', out)
        except Exception:
            st, d = 'FAIL', {'traceback': traceback.format_exc()}
            if re.search(r'has been closed|Target closed|Browser closed', d['traceback']):
                try: br.close()
                except Exception: pass
                br = pw.chromium.launch(headless=not a.headed)
        resq.put(('done', k, name, st, d, time.time() - t0))
    try: br.close(); pw.stop()
    except Exception: pass
    common._killall()

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--mode', default='basic', choices=['basic', 'advanced']); ap.add_argument('--target', default='server', choices=['server', 'web'])
    ap.add_argument('--quick', action='store_true'); ap.add_argument('--only', default=''); ap.add_argument('--headed', action='store_true')
    ap.add_argument('--workers', type=int, default=default_workers())
    args = ap.parse_args()
    try: import playwright.sync_api
    except ImportError:
        print('Playwright missing. Install: pip install playwright   then: python -m playwright install chromium'); sys.exit(2)
    global a
    lg = Logger('ui_' + args.mode + '_' + args.target); a = args
    try:
        if args.target == 'web': shared = start_target(lg, 'web')
        else: shared = start_server(lg, 'server_discovery.log')
        disc = discover(args, shared)
        if args.target == 'server':
            for p in common._procs: p.kill()
            del common._procs[:]; shared = None
        lg.log('presets', disc['presets'], 'models', disc['models'], 'disp', disc['disp'], 'inert', disc['inert'])
        build_cases(disc); names = [n for n, _ in CASES]
        if not names: lg.log('no cases selected'); return lg.finish()
        ctx = mp.get_context('spawn'); taskq = ctx.Queue(); resq = ctx.Queue(); W = max(1, min(args.workers, len(names)))
        for n in names: taskq.put(n)
        for _ in range(W): taskq.put(None)
        lg.prog = Progress(len(names), 'ui %s %s' % (args.mode, args.target)); lg.log('cases', len(names), 'workers', W)
        argd = dict(vars(args)); procs = {}; inflight = {}; started = set(); done = set(); respawns = [0]
        def spawn(k):
            p = ctx.Process(target=worker_main, args=(k, argd, disc, shared, lg.dir, taskq, resq), daemon=True); p.start(); procs[k] = p
        for k in range(W): spawn(k)
        while len(done) < len(names):
            try: m = resq.get(timeout=2)
            except Exception: m = None
            if m:
                if m[0] == 'log': lg.raw(m[2])
                elif m[0] == 'start': inflight[m[1]] = (m[2], time.time()); started.add(m[2])
                elif m[0] == 'done':
                    _, k, name, st, d, secs = m; inflight.pop(k, None); done.add(name); lg.record(name, st, secs, d)
                elif m[0] == 'fatal': lg.log('worker %d failed to start:\n%s' % (m[1], m[2]))
                continue
            for k, p in list(procs.items()):
                if p.is_alive(): continue
                procs.pop(k)
                if k in inflight:
                    name, t0 = inflight.pop(k); done.add(name); lg.record(name, 'FAIL', time.time() - t0, {'note': 'worker process died (see worker_%d.log)' % k})
                if len(started) < len(names) and respawns[0] < 3: respawns[0] += 1; spawn(k)
            if not procs and len(done) < len(names):
                for n in names:
                    if n not in done: done.add(n); lg.record(n, 'FAIL', 0, {'note': 'not run: all workers stopped (see worker_*.log)'})
        for p in procs.values(): p.join(10)
        for p in procs.values():
            if p.is_alive(): p.terminate()
        return lg.finish()
    except BaseException:
        lg.log(traceback.format_exc()); common._killall(); lg.finish(); raise

if __name__ == '__main__':
    mp.freeze_support(); sys.exit(main())
