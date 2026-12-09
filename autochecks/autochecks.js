// Auto-checks for the frontend logic, run headless against the real source.
const fs = require('fs'), path = require('path');
const ROOT = process.argv[2];
const RESULT = process.argv[3];
let fail = 0, pass = 0;
/**
 * Print a PASS/FAIL line and update the pass/fail counters.
 *
 * Inputs:
 *   name   : string - check label
 *   cond   : boolean - true if the check passed
 *   detail : string - optional detail shown in parentheses
 * Outputs:
 *   none - increments pass or fail
 */
const ok = (name, cond, detail) => {
  if (cond) { pass++; console.log('  PASS  ' + name + (detail ? '  (' + detail + ')' : '')); }
  else { fail++; console.log('  FAIL  ' + name + (detail ? '  (' + detail + ')' : '')); }
};

/**
 * Extract named top-level declarations from a source file without running the rest.
 *
 * Inputs:
 *   src   : string - JS source
 *   names : string[] - function/const/let names
 * Outputs:
 *   code : string - concatenated declarations; throws if a name is absent
 */
function extract(src, names) {
  let outSrc = '';
  for (const n of names) {
    let i = src.search(new RegExp('^(function|const|let)\\s+' + n + '\\b', 'm'));
    if (i < 0) throw new Error('not found: ' + n);
    let j = i, depth = 0, started = false;
    const isFn = /^function/.test(src.slice(i));
    if (isFn) {
      while (j < src.length) {
        const c = src[j];
        if (c === '{') { depth++; started = true; }
        else if (c === '}') { depth--; if (started && depth === 0) { j++; break; } }
        j++;
      }
    } else {
      let d = 0;
      while (j < src.length) {
        const c = src[j];
        if ('([{'.includes(c)) d++;
        else if (')]}'.includes(c)) d--;
        else if (d === 0 && (c === ';' || c === '\n')) { j++; break; }
        j++;
      }
    }
    outSrc += src.slice(i, j) + '\n';
  }
  return outSrc;
}

const simSrc = fs.readFileSync(path.join(ROOT, 'static/js/08-sim.js'), 'utf8');
const chartSrc = fs.readFileSync(path.join(ROOT, 'static/js/10-charts.js'), 'utf8');

const ctx = {};
const simCode = extract(simSrc, ['TIME_UNITS','timeUnitFromHeader','CLOCK_RE','SUFFIX_RE','parseTimeValue','normaliseTimeColumn']);
const chartCode = extract(chartSrc, ['flattenEarlyTransient','TRANSIENT_CUTOFF_S','computeFRatio','SLPM_PER_MOL_PER_S','computeOutletFlows','downloadCSV']);

// stubs so downloadCSV's real body runs and hands us the text
let csvText = null;
const sandbox = `
let simData = null;
class Blob { constructor(parts){ csvText = parts.join(''); } }
const URL = { createObjectURL: () => 'blob:x' };
const document = { createElement: () => ({ click(){} }) };
`;
const api = new Function('csvSink', `
  let csvText;
  ${sandbox}
  ${simCode}
  ${chartCode}
  return {
    parseTimeValue, normaliseTimeColumn, computeOutletFlows,
    csv(d){ simData = d; downloadCSV(); return csvText; }
  };
`)();

// ============ 5. EXPERIMENTAL DATA - unreadable time cells ============
console.log('\n== 5. time column with unreadable cells ==');
{
  const f = fs.readFileSync(path.join(ROOT, 'test-fixtures/exp-bad-time-cells.csv'), 'utf8')
    .trim().split(/\r?\n/).map(l => l.split(','));
  const raw = f.slice(1).map(r => r[0]);
  const r = api.normaliseTimeColumn(raw, f[0][0]);
  ok('bad cells dropped, good rows kept', r.seconds.length === 5 && r.keep.join(',') === '0,1,3,5,7',
     'kept ' + r.seconds.length + ' of ' + raw.length);
  ok('skipped count = 3', raw.length - r.seconds.length === 3);
  ok('values unscaled for a seconds header', r.seconds.join(',') === '0,60,180,240,300');
  ok('header unit detected (not inferred)', r.inferredUnit === false, r.note);
}
{
  const r = api.normaliseTimeColumn(['x','y','z'], 'time');
  ok('all-unreadable column reports not ok', r.ok === false && r.seconds.length === 0);
}

// ============ 5b. the existing fixtures ============
console.log('\n== 5b. fixture files ==');
const fixtures = {
  'exp-good-seconds.csv':        { note: /seconds/i },
  'exp-minutes-header.csv':      { note: /minutes/i, scale: 60 },
  'exp-clock-hhmmss.csv':        { note: /clock durations|suffix/i },
  'exp-iso-timestamps.csv':      { note: /wall-clock/i },
  'exp-minutes-not-seconds.csv': { note: /no unit in the header/i }
};
for (const [f, exp] of Object.entries(fixtures)) {
  const lines = fs.readFileSync(path.join(ROOT, 'test-fixtures', f), 'utf8')
    .trim().split(/\r?\n/).map(l => l.split(','));
  const hdr = lines[0][0];
  const col = lines.slice(1).map(r => r[0]);
  const r = api.normaliseTimeColumn(col, hdr);
  ok(f, r.ok && exp.note.test(r.note || ''), r.note);
}

// ============ 6. CSV EXPORT ============
console.log('\n== 6. CSV export ==');
const d = JSON.parse(fs.readFileSync(RESULT, 'utf8'));
const csv = api.csv(d);
const lines = csv.trim().split('\n');
const hdr = lines[0].split(',');
const Q = d.meta.Q_Feed, Y = d.meta.y_Feed;

ok('17 columns without a custom probe', hdr.length === 17, hdr.length + ' cols');
ok('v_out and both flows present',
   hdr.includes('v_out [m/s]') && hdr.includes('OutletComp1Flow [SLPM]') && hdr.includes('OutletComp2Flow [SLPM]'));
const badLen = lines.slice(1).filter(l => l.split(',').length !== hdr.length).length;
ok('every row has the header width', badLen === 0, lines.length - 1 + ' rows');
const badCell = lines.slice(1).filter(l => /NaN|Infinity|undefined|(^|,)(?=,)|,$/.test(l)).length;
ok('no NaN / Infinity / empty cells', badCell === 0);

const iF1 = hdr.indexOf('OutletComp1Flow [SLPM]'), iF2 = hdr.indexOf('OutletComp2Flow [SLPM]');
const iR  = hdr.indexOf('OutletComp1FlowRatio [-]');
const iV  = hdr.indexOf('v_out [m/s]'), iVr = hdr.indexOf('v_ratio [-]');
/**
 * Numeric value of column i in a CSV line.
 *
 * Inputs:
 *   l : string - CSV line
 *   i : number - column index
 * Outputs:
 *   v : number - parsed value
 */
const num = (l, i) => parseFloat(l.split(',')[i]);
const last = lines[lines.length - 1];
// t=0 is the bed at rest (v_out = 0, so both flows are 0); take the first row
// past the start transient but well before comp 1 breaks through.
const early = lines.slice(1).find(l => num(l, 0) >= 10);

ok('early: comp 1 flow ~ 0 (still being taken up)', Math.abs(num(early, iF1)) < 0.02 * Q * Y,
   't=' + num(early, 0) + ' s, ' + num(early, iF1).toPrecision(3) + ' SLPM');
ok('early: comp 2 flow ~ Q(1-y)', Math.abs(num(early, iF2) - Q * (1 - Y)) < 0.1 * Q,
   num(early, iF2).toPrecision(4) + ' vs ' + (Q * (1 - Y)).toPrecision(4));
ok('t=0 row: bed at rest, both flows 0', num(lines[1], iF1) === 0 && num(lines[1], iF2) === 0);
ok('end: comp 1 flow -> Q*y', Math.abs(num(last, iF1) - Q * Y) < 0.02 * Q,
   num(last, iF1).toPrecision(4) + ' vs ' + (Q * Y).toPrecision(4));
ok('end: comp 2 flow -> Q(1-y)', Math.abs(num(last, iF2) - Q * (1 - Y)) < 0.02 * Q,
   num(last, iF2).toPrecision(4) + ' vs ' + (Q * (1 - Y)).toPrecision(4));
ok('end: flows sum to Q_Feed', Math.abs(num(last, iF1) + num(last, iF2) - Q) < 0.02 * Q,
   (num(last, iF1) + num(last, iF2)).toPrecision(4) + ' vs ' + Q);
const rel = Math.abs(num(last, iF1) / (Q * Y) - num(last, iR)) / num(last, iR);
ok('comp1 flow / (Q*y) tracks the FlowRatio column', rel < 5e-3, 'rel diff ' + rel.toExponential(2));
const vBad = lines.slice(1).filter(l => {
  const vr = num(l, iVr); if (!vr) return false;
  return Math.abs(num(l, iV) / vr - d.meta.v0) / d.meta.v0 > 1e-6;
}).length;
ok('v_out = v_ratio x v0 on every row', vBad === 0, 'v0 = ' + d.meta.v0.toPrecision(6));
const mono = lines.slice(1).every((l, i, a) => i === 0 || num(l, 0) >= num(a[i - 1], 0));
ok('time column is monotonic', mono);

// ---- custom probe variant: 18 columns ----
const probePath = RESULT.replace(/\.json$/, '-probe.json');
if (fs.existsSync(probePath)) {
  console.log('\n== 6b. CSV export with a custom temperature probe ==');
  const dp = JSON.parse(fs.readFileSync(probePath, 'utf8'));
  const ph = api.csv(dp).trim().split('\n')[0].split(',');
  ok('18 columns with a custom probe', ph.length === 18, ph.length + ' cols');
  ok('probe column named and placed after Outlet T',
     ph[ph.indexOf('Outlet T [degC]') + 1] === 'T @ ' + dp.meta.tProbePct + '% [degC]',
     ph[ph.indexOf('Outlet T [degC]') + 1]);
  const plines = api.csv(dp).trim().split('\n');
  ok('every probe row has 18 cells',
     plines.slice(1).every(l => l.split(',').length === 18), plines.length - 1 + ' rows');
}

console.log('\n' + pass + ' passed, ' + fail + ' failed');
process.exit(fail ? 1 : 0);
