// Running a case: gathering the request, the run header and summary in the log, the solve request and its
// cancellation, and reading experimental files (time-unit detection, size limits, the format gate).
let simData = null;

let activeWorker = null;

let activeElapsedTimer = null;

let expData = null;

/**
 * Parses a spreadsheet cell as a float; non-finite results become null.
 *
 * Inputs:
 *   v : any - Raw cell value
 * Outputs:
 *   n : number|null - Finite number, or null
 */
function parseNumCell(v) {
  const n = parseFloat(v);
  return isFinite(n) ? n : null;
}


// Order matters: ms before min before m, h before s, so 'ms'/'min' aren't read
// as minutes/seconds. The engine works in seconds; scale = seconds per unit.
const TIME_UNITS = [
  [ /(^|[^a-z])(ms|msec|millisec\w*)([^a-z]|$)/i, 1e-3, "milliseconds" ],
  [ /(^|[^a-z])(h|hr|hrs|hour|hours)([^a-z]|$)/i, 3600, "hours" ],
  [ /(^|[^a-z])(m|min|mins|minute|minutes)([^a-z]|$)/i, 60, "minutes" ],
  [ /(^|[^a-z])(s|sec|secs|second|seconds)([^a-z]|$)/i, 1, "seconds" ]
];

/**
 * Detects a time unit (ms, h, min, s) stated in a column header, via TIME_UNITS
 * (checked in that order so 'ms' and 'min' are not read as 'm'/'s').
 *
 * Inputs:
 *   header : string - Time column header text
 * Outputs:
 *   unit : object|null - {scale: seconds per unit, label}, or null if no unit found
 */
function timeUnitFromHeader(header) {
  const h = String(header || "");
  for (const [ re, scale, label ] of TIME_UNITS) {
    if (re.test(h)) return { scale, label };
  }
  return null;
}


// hh:mm:ss(.sss) / mm:ss / h:mm:ss is a DURATION, not a time of day.
const CLOCK_RE = /^(\d{1,3}):([0-5]?\d)(?::([0-5]?\d(?:\.\d+)?))?$/;

const SUFFIX_RE = new RegExp(
  "^\\s*(?:(\\d+(?:\\.\\d+)?)\\s*(?:h|hr|hrs|hour|hours))?"
  + "\\s*(?:(\\d+(?:\\.\\d+)?)\\s*(?:m|min|mins|minute|minutes))?"
  + "\\s*(?:(\\d+(?:\\.\\d+)?)\\s*(?:s|sec|secs|second|seconds))?\\s*$", "i");

/**
 * Classifies one time cell: Date/timestamp -> {abs ms}; hh:mm:ss / mm:ss clock
 * or '1h 30m' suffix -> {rel s, fixed}; plain number -> {rel} in unknown units.
 *
 * Inputs:
 *   v : any - Raw time cell (number, string or Date)
 * Outputs:
 *   parsed : object|null - {rel|abs, kind, fixed?}, or null if unreadable
 */
function parseTimeValue(v) {
  if (v === null || v === undefined || v === "") return null;
  if (v instanceof Date) {
    return isFinite(v.getTime()) ? { abs: v.getTime(), kind: "timestamp" } : null;
  }
  if (typeof v === "number") {
    return isFinite(v) ? { rel: v, kind: "number" } : null;
  }
  const str = String(v).trim();
  if (str === "") return null;

  const clock = str.match(CLOCK_RE);
  if (clock) {
    const h = parseFloat(clock[1]), m = parseFloat(clock[2]);
    const sec = clock[3] !== undefined ? parseFloat(clock[3]) : null;

    // Two fields ('12:34') are mm:ss for a duration, not hh:mm.
    const seconds = sec === null ? h * 60 + m : h * 3600 + m * 60 + sec;
    return { rel: seconds, kind: "clock", fixed: true };
  }
  if (/[a-z]/i.test(str) && !/^[+-]?[\d.]+e[+-]?\d+$/i.test(str)) {
    const suf = str.match(SUFFIX_RE);
    if (suf && (suf[1] || suf[2] || suf[3])) {
      const seconds = (parseFloat(suf[1] || 0) * 3600)
        + (parseFloat(suf[2] || 0) * 60) + parseFloat(suf[3] || 0);
      return { rel: seconds, kind: "duration", fixed: true };
    }
    const ms = Date.parse(str);
    if (isFinite(ms)) return { abs: ms, kind: "timestamp" };
    return null;
  }
  const n = parseFloat(str);
  if (!isFinite(n)) {
    const ms = Date.parse(str);
    return isFinite(ms) ? { abs: ms, kind: "timestamp" } : null;
  }
  return { rel: n, kind: "number" };
}

/**
 * Converts a raw time column to seconds. >=80% timestamps -> seconds from the
 * earliest; any clock/suffix value -> as read; else header unit scale, else seconds.
 *
 * Inputs:
 *   rawValues : any[] [n_rows] - Raw time cells, one per body row
 *   header    : string - Time column header, used for the unit
 * Outputs:
 *   info : object - {seconds[], keep[] row indices, note, ok, inferredUnit}
 */
function normaliseTimeColumn(rawValues, header) {
  const parsed = rawValues.map(parseTimeValue);
  const good = parsed.filter(Boolean);
  if (good.length === 0) return { seconds: [], keep: [], note: null, ok: false };

  const absCount = good.filter(p => p.abs !== undefined).length;
  const unit = timeUnitFromHeader(header);
  let note;
  let toSeconds;

  // Mostly (>=80%) wall-clock timestamps: elapsed seconds from the earliest one.
  if (absCount >= good.length * 0.8) {
    const base = Math.min(...good.filter(p => p.abs !== undefined).map(p => p.abs));
    toSeconds = p => p.abs !== undefined ? (p.abs - base) / 1000 : null;
    note = "wall-clock timestamps, converted to seconds elapsed from the first row";
  } else if (good.some(p => p.fixed)) {
    toSeconds = p => p.rel !== undefined ? p.rel : null;
    note = "clock durations or unit suffixes (hh:mm:ss, 90 min, 1h 30m), "
      + "read as seconds";
  } else if (unit) {
    toSeconds = p => p.rel !== undefined ? p.rel * unit.scale : null;
    note = unit.scale === 1 ? "plain numbers, header says seconds"
      : `plain numbers, header says ${unit.label} - multiplied by ${unit.scale}`;
  } else {
    toSeconds = p => p.rel !== undefined ? p.rel : null;
    note = "plain numbers with no unit in the header - assumed to be seconds";
  }

  const seconds = [], keep = [];
  parsed.forEach((p, i) => {
    const v = p ? toSeconds(p) : null;
    if (v === null || !isFinite(v)) return;
    seconds.push(v);
    keep.push(i);
  });
  return { seconds, keep, note, ok: seconds.length > 0, inferredUnit: !unit };
}

/**
 * Finds a column index by header: exact case-insensitive match over all patterns
 * first, then substring match; patterns are tried in priority order.
 *
 * Inputs:
 *   headers  : string[] - Header row of the sheet
 *   patterns : string[] - Lower-case candidate names, highest priority first
 * Outputs:
 *   idx : number - Column index, or -1 if not found
 */
function findExpCol(headers, patterns, reject) {
  const lower = headers.map(h => String(h || "").toLowerCase().trim());
  for (const p of patterns) {
    const idx = lower.findIndex(h => h === p);
    if (idx >= 0) return idx;
  }
  const first = h => h.split(/[^a-z0-9]+/).filter(Boolean)[0] || "";
  for (const p of patterns) {
    const idx = lower.findIndex(h => !(reject && reject(h)) && (p.length >= 3 ? h.includes(p) : first(h) === p || (p !== "t" && first(h).startsWith(p))));
    if (idx >= 0) return idx;
  }
  return -1;
}

const EXP_MAX_BYTES = 250 * 1024 * 1024;
const EXP_MAX_ROWS = 2000000;
const EXP_SLOW_ROWS = 250000;

/**
 * Reports a rejected validation-data upload in #expDataStatus, the log and a toast.
 *
 * Inputs:
 *   name : string - Uploaded file name
 *   msg  : string - User-facing failure message
 * Outputs:
 *   void - updates #expDataStatus, logs error, shows toast
 */
function expFileFail(name, msg) {
  const el = document.getElementById("expDataStatus");
  if (el) el.innerHTML = `<span style="color:var(--red)">\u2717 ${escapeHtml(msg)}</span>`;
  log(`Experimental data upload failed for "${name}": ${msg}`, "err");
  showToast(msg, "err");
}

/**
 * Reads an uploaded .csv/.xlsx validation file with SheetJS, locates t, y_out,
 * q_out and T1..T4 columns, normalises time to s, sanity-checks, stores expData.
 * Rejects files > 250 MB, .json and non-spreadsheet extensions up front.
 *
 * Inputs:
 *   event : Event - change event of the file input
 * Outputs:
 *   void - sets expData, updates #expDataStatus, logs warnings, redraws charts
 */
function loadExpFile(event) {
  const input = event.target;
  const file = input.files[0];
  if (!file) return;

  const release = () => { try { input.value = ""; } catch (e) {} };
  if (file.size > EXP_MAX_BYTES) {
    release();
    return expFileFail(file.name, `That file is ${(file.size / 1048576).toFixed(0)} MB. `
      + `The limit is ${EXP_MAX_BYTES / 1048576} MB - export just the columns you need.`);
  }


  const ext = (file.name.match(/\.[^.]+$/) || [ "" ])[0].toLowerCase();
  // Catch the wrong file at the door rather than letting the spreadsheet reader
  // fail on it with a message about the file's internals.
  if (ext === ".json") {
    release();
    return expFileFail(file.name, "That is a .json file. If it is a case saved by this app, "
      + "load it with \"Load Case\" in the header. Validation data is a spreadsheet: "
      + ".csv, .xlsx or .xls.");
  }
  if (ext && ![ ".csv", ".xlsx", ".xls", ".xlsm", ".txt", ".tsv" ].includes(ext)) {
    release();
    return expFileFail(file.name, `"${ext}" is not a spreadsheet this can read. Save your data `
      + "as .csv or .xlsx - the template button above gives you the layout.");
  }
  const reader = new FileReader;
  reader.onerror = () => {
    release();
    expFileFail(file.name, "The file could not be read. It may be open in another "
      + "program, or on a drive that is no longer available.");
  };
  reader.onload = e => {
    release();
    try {
      const data = new Uint8Array(e.target.result);
      // Read text (non-.xlsx/.xls) files as UTF-8 when valid, so "T1 [°C]" is not mis-decoded.
      const isBin = (data[0] === 0x50 && data[1] === 0x4B) || (data[0] === 0xD0 && data[1] === 0xCF);
      let utf8 = false;
      if (!isBin) { try { new TextDecoder("utf-8", { fatal: true }).decode(data); utf8 = true; } catch (err) {} }
      const wb = XLSX.read(data, Object.assign({
        type: "array",
        cellDates: true
      }, utf8 ? { codepage: 65001 } : {}));
      const ws = wb.Sheets[wb.SheetNames[0]];
      const rows = XLSX.utils.sheet_to_json(ws, {
        header: 1,
        raw: true
      });
      if (rows.length < 2) throw new Error("No data rows found in the first sheet.");
      const headers = rows[0];
      const tCol = findExpCol(headers, [ "time", "t_s", "time_s", "t(s)", "t" ], h => h.includes("temp") || /^t[\s_(\[]*(c|k|f|degc|°c)\b/.test(h));
      const yCol = findExpCol(headers, [ "yout", "y_out", "y1", "y", "mole fraction" ]);
      const qCol = findExpCol(headers, [ "qout", "q_out", "q", "flow", "flowrate" ]);
      const TCols = [];
      // Thermocouple number per column (T1..T4 = probe 1..4); 0 = unnumbered.
      const TNums = [];
      for (let i = 1; i <= 4; i++) {
        const idx = findExpCol(headers, [ `t${i}`, `temp${i}`, `temperature${i}`, `t_${i}`, `t(${i})` ]);
        if (idx >= 0 && idx !== tCol) {
          TCols.push(idx);
          TNums.push(i);
        }
      }
      if (TCols.length === 0) {
        let TCol = findExpCol(headers, [ "t_c", "t_k", "t_f", "temp", "temperature", "t(c)", "t(k)", "t(f)", "tout" ]);
        if (TCol < 0) {
          const bareT = headers.findIndex((h, i) => String(h || "").trim() === "T" && i !== tCol);
          if (bareT >= 0) TCol = bareT;
        }
        if (TCol >= 0 && TCol !== tCol) {
          TCols.push(TCol);
          TNums.push(0);
        }
      }
      if (tCol < 0) throw new Error('Could not find a time column - expected a header like "t" or "time".');
      const Tcols = TCols.map((idx, j) => ({
        header: String(headers[idx] || `T${j + 1}`).trim(),
        probe: TNums[j],
        headerUnit: unitFromHeader(headers[idx], "T"),
        raw: [],
        values: []
      }));
      const bodyRows = rows.slice(1).filter(r => r && r.length);
      const timeInfo = normaliseTimeColumn(bodyRows.map(r => r[tCol]), headers[tCol]);
      if (!timeInfo.ok) {
        throw new Error(`The time column ("${String(headers[tCol] || "").trim()}") could not `
          + "be read. Seconds, minutes or hours (state the unit in the header), hh:mm:ss "
          + "durations, and date/time stamps are all understood.");
      }
      const t = timeInfo.seconds, y = [], q = [];
      timeInfo.keep.forEach(i => {
        const r = bodyRows[i];
        y.push(yCol >= 0 ? parseNumCell(r[yCol]) : null);
        q.push(qCol >= 0 ? parseNumCell(r[qCol]) : null);
        TCols.forEach((idx, j) => Tcols[j].raw.push(parseNumCell(r[idx])));
      });
      if (t.length === 0) throw new Error("No valid data rows could be parsed.");
      const skipped = bodyRows.length - t.length;
      if (t.length > EXP_MAX_ROWS) {
        throw new Error(`${t.length} rows is more than this can chart `
          + `(limit ${EXP_MAX_ROWS}). Down-sample the file first.`);
      }
      const tWarn = [];
      if (timeInfo.note) tWarn.push(`time column read as ${timeInfo.note}`);
      if (skipped > 0) {
        tWarn.push(`${skipped} row(s) had an unreadable time value and were skipped`);
      }
      if (t.length > EXP_SLOW_ROWS) {
        tWarn.push(`it has ${t.length} rows - every point is drawn on the `
          + "overlay, so charts will redraw slowly. Down-sampling it will not change the fit "
          + "statistics noticeably");
      }
      if (t.some(v => v < 0)) tWarn.push("it contains negative times");
      if (yCol >= 0) {
        const yBad = y.filter(v => v != null && isFinite(v) && (v < 0 || v > 1)).length;
        if (yBad) tWarn.push(`${yBad} row(s) have an outlet mole fraction outside 0 to 1 - `
          + "if the column is a percentage, divide it by 100");
      }
      if (qCol >= 0 && q.some(v => v != null && isFinite(v) && v < 0)) {
        tWarn.push("it contains a negative outlet flow");
      }
      let unsorted = 0;
      for (let i = 1; i < t.length; i++) if (t[i] < t[i - 1]) unsorted++;
      if (unsorted) tWarn.push(`${unsorted} row(s) go backwards in time`);
      const tSpan = Math.max(...t) - Math.min(...t);
      const tRun = gv("t_run");
      if (isFinite(tRun) && tRun > 0 && tSpan > 0 && timeInfo.inferredUnit) {
        if (tSpan < tRun / 20) {
          tWarn.push(`its time axis spans only ${tSpan.toPrecision(3)} against a run time of `
            + `${tRun.toPrecision(3)} s - if the file is in minutes or hours, convert it to seconds`);
        } else if (tSpan > tRun * 20) {
          tWarn.push(`its time axis spans ${tSpan.toPrecision(3)}, far beyond the run time of `
            + `${tRun.toPrecision(3)} s - check the units and t_run`);
        }
      }
      expData = {
        t,
        y,
        qRaw: q,
        q: [],
        qHeaderUnit: qCol >= 0 ? unitFromHeader(headers[qCol], "q") : null,
        Tcols,
        hasY: yCol >= 0,
        hasQ: qCol >= 0,
        hasT: Tcols.length > 0,
        fileName: file.name
      };
      applyExpUnits();
      expData.Tcols.forEach(c => {
        const f = c.values.filter(v => v !== null && isFinite(v)).sort((a, b) => a - b);
        const med = f.length ? f[f.length >> 1] : NaN;
        if (med > 200) tWarn.push(`${c.header} has a median of ${med.toFixed(0)} °C after conversion - if it is in K, set the T unit to K or write "${c.header} [K]" in the header`);
        if (med < -100) tWarn.push(`${c.header} has a median of ${med.toFixed(0)} °C after conversion - check the T unit`);
      });
      const found = [ "t" + (expData.hasY ? ", y_out" : "") + (expData.hasQ ? ", q_out" : "") + (expData.hasT ? ", " + Tcols.map(c => c.header).join(", ") : "") ];


      // q_out is not optional: the mass balance for q* integrates Q(t)y(t), so a missing
      // flow column silently degrades the result. Warn at upload, not only at use.
      const missingQ = !expData.hasQ
        ? `<br><span style="color:var(--orange)">⚠ No <b>q_out</b> column found.</span> The overlay and the `
          + `fit statistics still work, but the <b>experimental mass balance is not computed</b>: `
          + `\\(\\bar{t}_{comp}\\) integrates \\(Q(t)y(t)\\), and assuming a constant flow would bias `
          + `\\(q^{\\ast}\\) low. Add a <b>q_out</b> column and re-upload.`
        : "";
      const statusEl = document.getElementById("expDataStatus");
      statusEl.innerHTML = `<span style="color:var(--green)">✓ Loaded ${t.length} rows from "${escapeHtml(file.name)}"</span><br>Columns found: ${found}<br><span id="expUnitsNote">Units: ${escapeHtml(expUnitsNote())}</span>${missingQ}`;
      renderMath(statusEl);
      document.getElementById("expClearBtn").style.display = "block";
      log(`Experimental data loaded: ${t.length} rows from "${file.name}" (${found}). Units: ${expUnitsNote()}.`, "ok");
      if (!expData.hasQ) {
        log(`Experimental mass balance not computed for "${file.name}": the file has no outlet-flow `
          + "column. The composite retention time integrates Q(t)y(t), and a constant outlet flow is "
          + "not a safe assumption, so no q* is reported. The overlay and the RMSE/MAE/R2 fit "
          + "statistics are unaffected.", "warn");
        showToast("Experimental mass balance not computed - the file has no outlet-flow "
          + "(q_out) column.", "warn", 8000);
      } else {
        showToast(`Loaded ${t.length} rows from ${file.name}`);
      }
      const tw = tWarn.filter(w => !w.startsWith("time column read as"));
      if (tw.length) showToast(`${file.name}: ${tw[0]}${tw.length > 1 ? ` (+${tw.length - 1} more in the Logs tab)` : ""}`, "warn", 8000);
      tWarn.forEach(w => log(`Experimental data: ${w}. The overlay will still be drawn - `
        + "check it lines up before drawing conclusions.", "warn"));
      document.getElementById("expValidationTab").style.display = expData.hasY ? "block" : "none";
      if (simData) {
        renderCharts(simData);
      }
      // The upload control is on this tab, so re-render it in place.
      if (document.getElementById("expValidationTab").classList.contains("active")) renderExpValidationTab();
    } catch (err) {
      document.getElementById("expDataStatus").innerHTML = `<span style="color:var(--red)">✗ ${escapeHtml(err.message)}</span>`;
      log(`Experimental data upload failed for "${file.name}": ${err.message}`, "err");
      showToast(err.message, "err");
      openSectionByTitle("Experimental Validation");
    }
  };
  reader.readAsArrayBuffer(file);
}

/**
 * Drops loaded experimental data, refreshes the validation tab if open and
 * redraws charts without the overlay.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - clears expData, hides #expClearBtn
 */
function clearExpData() {
  expData = null;
  document.getElementById("expDataStatus").innerHTML = "";
  document.getElementById("expClearBtn").style.display = "none";
  const evTab = document.getElementById("expValidationTab");
  if (evTab.classList.contains("active")) renderExpValidationTab();
  if (simData) renderCharts(simData);
}


const FMT_GATE = {
  exp: {
    title: "Validation data format",
    key: "bt_gate_exp",
    inputId: "expFileInput",
    template: () => downloadExpTemplate(),
    body: `<p>A spreadsheet (<code>.csv</code>, <code>.xlsx</code>, <code>.xls</code>) - one row per
      sample, headers on the first row of the first sheet. Headers are matched by name, not position,
      and are case-insensitive.</p>
      <h4>Columns</h4>
      <table class="res-table"><tbody>
        <tr><td><code>t</code></td><td class="val">required</td><td>Elapsed time. Seconds unless the header says
          otherwise (<code>time [min]</code>, <code>t_hours</code>); <code>hh:mm:ss</code> and date/time stamps also read.</td></tr>
        <tr><td><code>y_out</code></td><td class="val">for the fit</td><td>Outlet mole fraction of Component 1 [-], 0 to 1.</td></tr>
        <tr><td><code>q_out</code></td><td class="val">for q*</td><td>Outlet flow, in the same unit as \\(Q_{feed}\\) by default
          (SLPM, SCCM, NLPM, LPM, mol/s, ... - pick another under <i>q_out unit</i> on the Experimental validation tab, or write it in the
          header: <code>q_out [SCCM]</code>). Without it the equilibrium loading cannot be computed - a constant flow
          is not a safe assumption.</td></tr>
        <tr><td><code>T1</code></td><td class="val">optional</td><td>Thermocouple in °C, K or °F (<i>T unit</i> on the Experimental validation tab, or
          <code>T1 [K]</code>). Up to four as <code>T1</code>..<code>T4</code>.</td></tr>
      </tbody></table>
      <h4>Units for your file</h4>
      <div class="two-col" style="max-width:420px">
        <div class="field"><label for="gateQUnit">\\(q_{out}\\) unit</label><select id="gateQUnit" onchange="onGateUnitChange()"></select></div>
        <div class="field"><label for="gateTUnit">\\(T\\) unit</label><select id="gateTUnit" onchange="onGateUnitChange()"></select></div>
      </div>
      <p class="tip" style="margin-top:4px">Pick the units your instruments log in. The template is written in them, with the
      unit in each header (<code>q_out [SCCM]</code>, <code>T1 [K]</code>), so a file filled in from it is read correctly
      whatever these are set to later. Everything is converted to SLPM and °C on upload.</p>
      <p>Anything else in the file is ignored. Download the template, replace the example rows with your
      data, and keep the header row as it is.</p>`
  },
  case: {
    title: "Case file format",
    key: "bt_gate_case",
    inputId: "reportFileInput",
    template: () => downloadCaseTemplate(),
    body: `<p>A case file is the <code>.json</code> written by <b>Save Case</b> in this app. It is not a
      data file and not something to write by hand - load one you saved earlier, or start from the
      template below.</p>
      <h4>What it carries</h4>
      <ul>
        <li>Every input, the isotherm models and their fitted constants, the mass-transfer and
          mixing-rule selections.</li>
        <li>The full output time-series, if a simulation had been run when it was saved - those charts
          redraw without re-solving.</li>
      </ul>
      <p>Loading replaces the entire current setup. Save the case you have open first if you want to
      keep it.</p>`
  }
};
let fmtGateKind = null;

/**
 * Shows the file-format modal for 'exp' or 'case' before the file picker; if the
 * user chose 'don't show again' (localStorage key) it opens the picker directly.
 *
 * Inputs:
 *   kind : string - FMT_GATE key: 'exp' or 'case'
 * Outputs:
 *   void - opens #fmtModal or clicks the file input
 */
function openFormatGate(kind) {
  const g = FMT_GATE[kind];
  if (!g) return;
  let skip = false;
  try { skip = localStorage.getItem(g.key) === "1"; } catch (e) {}
  if (skip) return document.getElementById(g.inputId).click();
  fmtGateKind = kind;
  document.getElementById("fmtModalTitle").textContent = g.title;
  const body = document.getElementById("fmtModalBody");
  body.innerHTML = g.body;
  if (kind === "exp") syncGateUnits();
  renderMath(body);
  document.getElementById("fmtSkipAgain").checked = false;
  document.getElementById("fmtModal").hidden = false;
}

/**
 * Copies the options and current value of the sidebar q_out/T unit selects
 * into the modal's gate selects.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - updates #gateQUnit and #gateTUnit
 */
function syncGateUnits() {
  [ [ "gateQUnit", "expQUnit" ], [ "gateTUnit", "expTUnit" ] ].forEach(([gId, sId]) => {
    const g = document.getElementById(gId), s = document.getElementById(sId);
    if (!g || !s) return;
    g.innerHTML = s.innerHTML;
    g.value = s.value;
  });
}

/**
 * Pushes the modal's unit choices back to the sidebar selects and re-applies
 * experimental units.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - updates #expQUnit/#expTUnit, calls onExpUnitChange
 */
function onGateUnitChange() {
  [ [ "gateQUnit", "expQUnit" ], [ "gateTUnit", "expTUnit" ] ].forEach(([gId, sId]) => {
    const g = document.getElementById(gId), s = document.getElementById(sId);
    if (g && s) s.value = g.value;
  });
  onExpUnitChange();
}

/**
 * Closes the format modal, storing the skip flag in localStorage if ticked.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - hides #fmtModal, resets fmtGateKind
 */
function closeFormatGate() {
  const g = FMT_GATE[fmtGateKind];
  const cb = document.getElementById("fmtSkipAgain");
  if (g && cb && cb.checked) {
    try { localStorage.setItem(g.key, "1"); } catch (e) {}
  }
  document.getElementById("fmtModal").hidden = true;
  fmtGateKind = null;
}

/**
 * Downloads the template for the file kind the modal is showing.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - triggers the template download
 */
function fmtGateTemplate() {
  const g = FMT_GATE[fmtGateKind];
  if (g) g.template();
}

/**
 * Closes the format modal and opens the corresponding file picker.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - clicks the gate's file input
 */
function fmtGateChoose() {
  const g = FMT_GATE[fmtGateKind];
  closeFormatGate();
  if (g) document.getElementById(g.inputId).click();
}

/**
 * Downloads a sample validation CSV (t, y_out, q_out, T1) with q_out and T
 * converted from SLPM/degC to the units selected, and the units written in headers.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - downloads validation_data_template.csv, logs a note
 */
function downloadExpTemplate() {
  const sample = [ [ 0, 0.000, 2.00, 23.1 ], [ 900, 0.000, 2.00, 23.4 ], [ 1500, 0.010, 1.98, 28.6 ], [ 1800, 0.120, 1.95, 45.2 ], [ 2100, 0.220, 1.97, 38.7 ], [ 2700, 0.245, 1.99, 29.1 ], [ 3600, 0.250, 2.00, 23.6 ] ];
  const qSel = document.getElementById("expQUnit").value;
  const qKey = Q_UNITS[qSel] ? qSel : qUnitKey();
  const T = gv("T_Feed") + T_std, P = gv("P_Feed") * 1e5;
  const per = toSLPM(1, qKey, T, P, qKey === qUnitKey() ? gv("Q_Tref") : (Q_UNITS[qKey].ref || [ 0 ])[0], qKey === qUnitKey() ? gv("Q_Pref") : (Q_UNITS[qKey].ref || [ 0, 1 ])[1]);
  const tKey = document.getElementById("expTUnit").value;
  const fromC = c => tKey === "K" ? c + T_std : tKey === "F" ? c * 9 / 5 + 32 : c;
  const tLbl = tKey === "C" ? "°C" : tKey === "K" ? "K" : "°F";
  const rows = [ [ "t", "y_out", `q_out [${Q_UNITS[qKey].label}]`, `T1 [${tLbl}]` ], ...sample.map(r => [ r[0], r[1], +(r[2] / per).toPrecision(4), +fromC(r[3]).toFixed(2) ]) ];
  const csv = rows.map(r => r.join(",")).join("\n");
  const blob = new Blob([ csv ], {
    type: "text/csv"
  });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "validation_data_template.csv";
  a.click();
  log(`Template CSV downloaded - t [s], y_out [-], q_out [${Q_UNITS[qKey].label}], T1 [${tLbl}]. Replace the example rows with `
    + "your measured data and re-upload. Fill q_out as well as y_out: both are needed to reduce the run "
    + "to an equilibrium loading on the Experimental validation tab.", "ok");
}

/**
 * Collects all sidebar inputs into the /api/simulate request body, with unit
 * conversions (T_amb to K, r_p mm->m, Rc um->m, Q_Feed in SLPM).
 *
 * Inputs:
 *   none
 * Outputs:
 *   params : object - Simulation parameter payload for the backend
 */
function gatherSimParams() {
  const mode = document.getElementById("simMode").value;
  const y_Feed = yFeedEff();
  const gas1 = document.getElementById("gas1").value, gas2 = document.getElementById("gas2").value;
  return {
    mode,
    y_Feed,
    T_Feed_C: gv("T_Feed"),
    P_Feed_bar: gv("P_Feed"),
    T_amb: gv("T_ambient") + T_std,
    N_grid: Math.round(gv("N_grid")),
    tProbePct: gv("tProbePct"),
    flowMode: document.getElementById("flowInputMode").value,
    Q_Feed: feedQ_SLPM(),
    v0_input: gv("v0_input"),
    t_run: gv("t_run"),
    L_column: gv("L_column"),
    r_in: gv("r_in"),
    r_out: gv("r_out"),
    epsilon: gv("epsilon"),
    epsilon_p: gv("epsilon_p"),
    r_p: gv("r_p") * 1e-3,
    tort: gv("tort"),
    mu: gv("mu"),
    rho_s: gv("rho_s"),
    Cp_s: gv("Cp_s"),
    Cp_gas: gv("Cp_gas"),
    k_z: gv("k_z"),
    h_in: gv("h_in"),
    h_out: gv("h_out"),
    rho_w: gv("rho_w"),
    Cp_w: gv("Cp_w"),
    k_w: gv("k_w"),
    gas1,
    gas2,
    comp1: compParamsForCalc(1),
    comp2: compParamsForCalc(2),
    isothermMode,
    dispModel: document.getElementById("dispModel").value,
    DL_custom: document.getElementById("dispModel").value === "custom" ? gv("DL_custom") : undefined,
    heatCfg1: compState[1].heatCfg || {
      mode: "auto"
    },
    heatCfg2: compState[2].heatCfg || {
      mode: "auto"
    },
    r_pore: gv("r_pore"),
    Dc1: gv("Dc1"),
    Rc1: gv("Rc") * 1e-6,
    Dc2: gv("Dc2"),
    Rc2: gv("Rc") * 1e-6,
    kLDF1: gv("kLDF1"),
    kLDF2: gv("kLDF2"),
    useKnudsenSolo: document.getElementById("chkKnudsenSolo").checked,
    useErgunInertial: document.getElementById("chkErgunInertial").checked,
    inletBC: (document.getElementById("inletBC") || {}).value || "velocity",
    thermalMode: document.getElementById("thermalMode").value,
    dmMode: document.getElementById("dmMode").value,
    Dm_custom: document.getElementById("dmMode").value === "custom" ? gv("Dm_custom") : undefined,
    resFlags: {
      film: document.getElementById("chkFilm").checked,
      macro: document.getElementById("chkMacro").checked,
      knudsen: document.getElementById("chkKnudsen").checked,
      micro: document.getElementById("chkMicro").checked
    },
    mtcMode
  };
}


/**
 * Writes a compact run header to the log: case, mode, feed, column, adsorbent,
 * isotherms, heats, mass transfer and numerics, so a copied log is self-describing.
 *
 * Inputs:
 *   p : object - Parameters from gatherSimParams()
 * Outputs:
 *   void - appends header lines to the log
 */
function logRunHeader(p) {
  const sep = "-".repeat(64);
  log(sep, "info");
  const name = (document.getElementById("reportName") || {}).value || "(unnamed case)";
  const presetEl = document.getElementById("presetSel");
  const presetTxt = presetEl && presetEl.selectedOptions[0]
    ? presetEl.selectedOptions[0].textContent : "-";
  log(`RUN  ${name}  |  ${p.mode === "des" ? "DESORPTION" : "ADSORPTION"}  |  ${new Date().toLocaleString()}`, "info");
  log(`  Parameters   ${presetTxt}`, "info");
  if (gv("y_Feed") > Y_FEED_MAX) log(`  Note         y_Feed = ${gv("y_Feed")} solved as y1 = ${Y_FEED_MAX}, y2 = ${(1 - Y_FEED_MAX).toExponential(0)} (pure Comp 1 limit)`, "info");
  log(`  Feed         y1 = ${p.y_Feed}, ${p.T_Feed_C} degC, ${p.P_Feed_bar} bar`
    + `, ${p.flowMode === "v0" ? `v0 = ${p.v0_input} m/s` : `Q = ${gv("Q_Feed")} ${qUnitLabel(qUnitKey())}${qUnitKey() === "SLPM" ? "" : ` (= ${p.Q_Feed.toPrecision(5)} SLPM)`}`}`
    + `  |  ambient ${(p.T_amb - T_std).toFixed(2)} degC`, "info");
  log(`  Column       L = ${p.L_column} m, r_in/r_out = ${p.r_in}/${p.r_out} m`
    + `, eps = ${p.epsilon}, eps_p = ${p.epsilon_p}, r_p = ${(p.r_p * 1e3).toFixed(4)} mm`, "info");
  log(`  Adsorbent    rho_s = ${p.rho_s} kg/m3, Cp_s = ${p.Cp_s} J/kg.K, Cp_gas = ${p.Cp_gas} J/mol.K (molar)`, "info");
  log(`  Isotherms    ${p.gas1}: ${p.comp1.model}  |  ${p.gas2}: ${p.comp2.model}`
    + `  |  mixing: ${p.isothermMode === "competitive" ? "extended Langmuir" : "IAST"}`
    + `  |  basis: ${p.comp1.params._basis || "bar"}`, "info");
  log(`  Heat of ads. ${p.gas1}: ${p.heatCfg1.mode}  |  ${p.gas2}: ${p.heatCfg2.mode}`, "info");
  log(`  Thermal mode: ${thermalModeLabel(p.thermalMode)}`, "info");
  log(`  Molecular diffusivity D_m: ${dmModeLabel(p.dmMode, p.Dm_custom)}`, "info");
  log(`  Mass transf. ${p.mtcMode}`
    + (p.mtcMode === "combined"
        ? ` [${Object.entries(p.resFlags).filter(([, v]) => v).map(([k]) => k).join(", ") || "none"}]`
        : ""), "info");
  log(`  Numerics     N_grid = ${p.N_grid}, t_run = ${p.t_run} s`
    + `, momentum: ${p.useErgunInertial ? "Ergun (viscous + inertial)" : "Darcy (viscous only)"}`
    + `, inlet: ${p.inletBC === "molar" ? "molar flow fixed" : "velocity fixed"}`
    + `, D_L: ${typeof DISP_MODELS !== "undefined" && DISP_MODELS[p.dispModel] ? dispLabel(p.dispModel, p.DL_custom) : p.dispModel}`, "info");
  log(sep, "info");
}


/**
 * Logs closing figures from result.meta: integrator used, q* and breakthrough
 * times, final outlet y1 and bed T, mole-closure and Comp 2 equilibrium deviation.
 *
 * Inputs:
 *   result : object - Response of /api/simulate {out, meta}
 * Outputs:
 *   void - appends summary lines to the log
 */
function logRunSummary(result) {
  const m = result && result.meta;
  if (!m) return;
  log(`  Integrator   ${m.solver ? m.solver.label : "-"}`
    + (m.solver && m.solver.engine ? `, ${m.solver.engine === "C" ? "C" : "Python"} engine` : "")
    + (m.solver && m.solver.fallback ? "  [FALLBACK - unconstrained]" : ""), "ok");
  log(`  Equilibrium  q1* = ${m.q1e.toFixed(4)} mol/kg, q2* = ${m.q2e.toFixed(4)} mol/kg`
    + `  |  t_bt,1 = ${m.bt1.toFixed(1)} s, t_bt,2 = ${m.trace2 ? `n/a (trace, y2 = ${m.y2_feed.toExponential(0)})` : `${m.bt2.toFixed(1)} s`}`, "ok");
  log(`  Final state  y1,out = ${result.out.y1out[result.out.y1out.length - 1].toFixed(5)}`
    + `  |  bed T = ${m.mb1.T_bed_final_C.toFixed(2)} degC`
    + `  |  ${result.out.time.length} reported time points`, "ok");
  const cl = (mb, i) => mb && ("n_in" in mb)
    ? `Comp ${i} ${mbClosurePct(mb).toFixed(3)}%` : `Comp ${i} n/a`;
  const c1 = `mole closure ${cl(m.mb1, 1)}, ${cl(m.mb2, 2)}`;
  log(`  Balances     ${c1}  |  Comp 2 equilibrium deviation = ${m.trace2 ? "not assessed (trace Comp 2)" : `${m.mb2.err_pct.toFixed(2)}%`}`
    + "  - the Mass balance tab says what each of these measures.", "ok");
  log("-".repeat(64), "ok");
}

let activeAbortController = null;

/**
 * Asks /api/cp_gas for the NIST mixture Cp at feed T/composition and shows the
 * % difference from the entered Cp_gas (red if >5%), with a 'use this' link.
 *
 * Inputs:
 *   none
 * Outputs:
 *   Promise<void> - updates #cpGasCheckResult
 */
async function checkCpGasVsNist() {
  const resultEl = document.getElementById("cpGasCheckResult");
  resultEl.style.display = "inline";
  resultEl.style.color = "var(--muted)";
  resultEl.textContent = "Checking…";
  try {
    const body = {
      y_Feed: gv("y_Feed"),
      T_Feed_C: gv("T_Feed"),
      gas1: document.getElementById("gas1").value,
      gas2: document.getElementById("gas2").value
    };
    const res = await fetch("/api/cp_gas", {
      method: "POST",
      headers: {
        "Content-Type": "application/json"
      },
      body: JSON.stringify(body)
    });
    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.detail || res.statusText);
    }
    const {Cp_gas: nistVal} = await res.json();
    const enteredVal = gv("Cp_gas");
    const diffPct = Math.abs(enteredVal - nistVal) * 100 / Math.max(Math.abs(nistVal), 1e-12);
    resultEl.style.color = diffPct > 5 ? "var(--red)" : "var(--green)";
    resultEl.innerHTML = `NIST: <b>${nistVal.toFixed(2)}</b> J/mol.K (${diffPct.toFixed(1)}% from entered) ` + `<a href="#" onclick="document.getElementById('Cp_gas').value=${nistVal.toFixed(4)};document.getElementById('cpGasCheckResult').style.display='none';return false;">use this</a>`;
  } catch (e) {
    resultEl.style.color = "var(--red)";
    resultEl.textContent = `Check failed: ${e.message}`;
  }
}

/**
 * Clears simData and resets result tables/cards to placeholders; marks the chart
 * grid stale.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - resets #paramsTable, #dataTable, #mbCards, #dataNote
 */
function clearResultsDisplay() {
  simData = null;
  if (typeof v5SetStale === "function") v5SetStale(false);
  const grid = document.getElementById("chartGrid");
  if (grid) grid.classList.add("stale");
  const placeholderRow = '<tr><td style="color:var(--muted)">Run simulation first</td></tr>';
  const paramsTable = document.getElementById("paramsTable");
  if (paramsTable) paramsTable.innerHTML = placeholderRow;
  const dataTable = document.getElementById("dataTable");
  if (dataTable) dataTable.innerHTML = placeholderRow;
  const dataNote = document.getElementById("dataNote");
  if (dataNote) dataNote.innerHTML = "";
  const mbCards = document.getElementById("mbCards");
  if (mbCards) mbCards.innerHTML = '<div class="chart-card"><div class="tip">Run simulation first</div></div>';
  const evTab = document.getElementById("expValidationTab");
  if (evTab && evTab.classList.contains("active")) renderExpValidationTab();
}

/**
 * Validates inputs, POSTs gathered params to /api/simulate (abortable), then
 * renders charts/results and logs; flags fallback-solver runs and separates
 * cancel, backend-down (TypeError) and solver errors.
 *
 * Inputs:
 *   none
 * Outputs:
 *   Promise<void> - sets simData, updates status bar, charts, results, log
 */
async function runSimulation() {
  const btn = document.getElementById("runBtn"), cancelBtn = document.getElementById("cancelBtn");
  let problems;
  // A validator fault must not brick Run: this is async from onclick, so a throw
  // would be an unhandled rejection and the button would silently do nothing.
  try {
    problems = validateInputs();
  } catch (err) {


    log(`The pre-flight validation could not be completed: ${err && err.message ? err.message : err}. `
      + "The run was not started, because the inputs could not be confirmed as "
      + "valid.", "err");
    showToast("Pre-flight check failed - see the Logs tab", "err");
    return;
  }
  if (problems.length) {
    log(`Pre-flight FAILED - ${problems.length} of ${lastPreflightCount} inputs are `
      + `outside their allowed range. Nothing was sent to the solver.`, "err");
    problems.forEach(([id, msg]) => log(`  [${id}] ${msg}.`, "err"));
    showToast(problems.length === 1
      ? problems[0][1]
      : `${problems.length} inputs need fixing - see the Logs tab`, "err");
    const first = document.getElementById(problems[0][0]);
    if (first) {
      if (window.innerWidth <= 1060 && typeof toggleDrawer === "function") toggleDrawer(true);
      openSectionByTitle_forField(first);
      first.focus({ preventScroll: false });
      first.scrollIntoView({ block: "center", behavior: "smooth" });
    }
    return;
  }
  logHistory = [];
  (lastAdvisories || []).forEach(([id, msg]) => log(`Advisory - ${msg}. This field only `
    + "feeds the suggested k_z / h_out values; the solver never sees it, so the run "
    + "continues.", "warn"));
  log(`Pre-flight: ${lastPreflightCount} inputs checked (operating conditions, geometry, `
    + `thermal, isotherm parameters, mass-transfer) - all within bounds.`, "ok");
  clearResultsDisplay();
  btn.style.display = "none";
  cancelBtn.style.display = "inline-block";
  setStatus("running", "Running...");
  setProgress(1);
  document.getElementById("stBT").style.display = "none";
  const startTime = Date.now();
  if (activeElapsedTimer) clearInterval(activeElapsedTimer);
  activeElapsedTimer = setInterval(() => {
    document.getElementById("stElapsed").textContent = ((Date.now() - startTime) / 1000).toFixed(0) + "s";
  }, 500);
  let params;
  try {
    params = gatherSimParams();
  } catch (e) {
    log("ERROR building parameters: " + e.message, "err");
    showToast("Check your inputs: " + e.message, "err");
    setStatus("error", "Error");
    resetRunButtons();
    return;
  }
  if (!isNaN(params.tProbePct) && (params.tProbePct < 0 || params.tProbePct > 100)) {
    log(`ERROR: Custom T probe location (${params.tProbePct}%) must be between 0 and 100, or left blank.`, "err");
    setStatus("error", "Error");
    resetRunButtons();
    return;
  }
  const auto = typeof autoRunActive === "function" && autoRunActive();
  if (auto) {
    let est = NaN;
    try { est = autoTrunEstimate(); } catch (e) { /* fall back to the t_run on screen */ }
    if (isFinite(est)) params.t_run = est;
  }
  const trunSuggestionEl = document.getElementById("trunSuggestion");
  if (!auto && trunSuggestionEl && trunSuggestionEl.textContent.includes("⚠")) {
    log("⚠ t_run is below the suggested 4× - 6× equilibrium-breakthrough window. The concentration front may still resolve, but the thermal wave will not have relaxed by the end of the run. See the note under t_run in the Run panel.", "warn");
  }
  activeAbortController = new AbortController;


  logRunHeader(params);
  window.__btRunStart = performance.now();
  if (auto) log(`Run length chosen automatically: ${params.t_run} s. The run is extended if the outlet `
    + "has not reached its end state or the temperatures are still moving.", "info");
  log("Sending the case to the solver...", "info");
  setProgress(15);
  try {
    let result, ext = 0, trimmed = false, kept = null, keptT = 0;
    try {
    for (;;) {
      const res = await fetch("/api/simulate", {
        method: "POST",
        headers: {
          "Content-Type": "application/json"
        },
        body: JSON.stringify(params),
        signal: activeAbortController.signal
      });
      setProgress(75);
      if (!res.ok) {
        const errBody = await res.json().catch(() => ({
          detail: res.statusText
        }));
        throw new Error(errBody.detail || "Request failed");
      }
      result = await res.json();
      kept = result;
      keptT = params.t_run;
      if (!auto) break;
      const end = runEndTime(result);
      // Finished well before the end: run once more to 1.3x the end-state time, so
      // the chart is not mostly a flat tail.
      if (end.done && !trimmed && isFinite(end.t) && end.t > 0 && 1.3 * end.t < 0.5 * params.t_run) {
        trimmed = true;
        params.t_run = Math.max(10, Math.round(1.3 * end.t));
        setStatus("running", `Finished at ${Math.round(end.t)} s; tidying the run length...`);
        continue;
      }
      if (end.done || ext >= 4 || params.t_run >= 1e6) break;
      ext++;
      const was = params.t_run;
      params.t_run = Math.min(1e6, Math.round(was * 2));
      log(`Not finished at ${was} s (${params.mode === "des" ? "outlet still above 0.01 % of the feed" : "outlet not yet at the feed"}`
        + " or temperatures still moving): running again for " + `${params.t_run} s.`, "info");
      setStatus("running", `Extending the run to ${params.t_run} s...`);
      setProgress(15);
    }
    } catch (err) {
      if (!kept) throw err;
      result = kept;
      params.t_run = keptT;
      log(`A later attempt did not finish (${err.name === "AbortError" ? "cancelled" : err.message}); `
        + `showing the last completed result, run length ${keptT} s.`, "warn");
    }
    if (auto) {
      const tr = document.getElementById("t_run");
      if (tr) tr.value = params.t_run;
      if (typeof updateTrunSuggestion === "function") updateTrunSuggestion();
      if (!runIsComplete(result)) log(`The run stopped at ${params.t_run} s before reaching its end state; `
        + "the results show the column up to that time.", "warn");
    }
    window.simRunInfo = { autoRun: !!auto };   // how this run's length was chosen (report); kept off the engine payload
    simData = result;
    if (result.meta && typeof result.meta.bt1 === "number") {
      document.getElementById("stBT").style.display = "flex";
      document.getElementById("btVal").textContent = result.meta.bt1.toFixed(0) + "s";
    }
    renderCharts(simData);
    renderResults(simData);
    setStatus("done", "Complete");
    setProgress(0);
    const wall = window.__btRunStart ? (performance.now() - window.__btRunStart) / 1000 : null;
    log("✓ Simulation complete"
      + (wall !== null ? ` in ${wall.toFixed(1)} s wall clock` : "")
      + " - see the Charts, Mass balance, and Computed params tabs.", "ok");
    logRunSummary(result);
    const sessKept = typeof sessionRecord === "function" ? sessionRecord(result) : null;
    if (sessKept) log(`Kept in this session's runs (Case library tab) as ${sessKept}; the list is erased when the tab closes.`, "info");
    // Engine warnings (low pressure drop, a mass balance on a tiny uptake, y1 below -1e-5): yellow in the log.
    const warns = (result.meta && Array.isArray(result.meta.warnings)) ? result.meta.warnings : [];
    warns.forEach(w => log("⚠ " + w, "warn"));
    const sv = result.meta && result.meta.solver;
    // Fallback integrator finished the run: it lacks CVODE's non-negativity
    // constraints, so the mass balance must be checked before using the result.
    if (sv && sv.fallback) {


      const failed = (sv.attempts || []).filter(a => !a.ok)
        .map(a => `${a.solver} (${a.error || "failed"})`).join("; ");
      log(`⚠ This run was finished by the FALLBACK solver, ${sv.label}. `
        + `The primary solver did not converge: ${failed}. The fallback integrates `
        + `the same equations but without the non-negativity constraints, so check `
        + `the Mass balance tab before using this result.`, "warn");
      showToast(`Fallback solver used (${sv.label}) - check the mass balance.`, "warn", 7000);
    } else if (warns.length) {
      showToast(warns.length === 1 ? `Complete, with a warning: ${warns[0].split(":")[0].toLowerCase()} - see the Logs tab`
        : `Complete, with ${warns.length} warnings - see the Logs tab`, "warn", 7000);
    } else {
      showToast("Simulation complete");
    }
    if (sv && sv.order_capped_at_s != null) {
      log(`Solver note: CVODE stalled at t = ${sv.order_capped_at_s.toPrecision(4)} s and was restarted from that `
        + "state with its order capped at 4. The result is valid; the run just took the slower path there.", "info");
    }
    cleanupWorker();
  } catch (e) {
    if (e.name === "AbortError") {
      log("Simulation cancelled by user.", "warn");
      setStatus("ready", "Cancelled");
      setProgress(0);
    // fetch() rejects with TypeError when no server answered: the backend process
    // has stopped - report that, not a solver fault the user could fix in inputs.
    } else if (e instanceof TypeError) {


      log("The local server did not respond, so the run was not started. The application "
        + "process behind this page has stopped; start the Breakthrough Simulator again "
        + "and reload this tab. Your inputs are still on screen - save the case first if "
        + "you want to keep them.", "err");
      showToast("The application backend has stopped - restart it and reload this tab", "err", 10000);
      setStatus("error", "Backend not responding");
      setProgress(0);
    } else {
      log("Solver error: " + e.message, "err");
      showToast("Solver error - see the Logs tab", "err");
      setStatus("error", "Error");
      setProgress(0);
      console.error(e);
    }
    cleanupWorker();
  }
}

/**
 * Clears the abort controller and elapsed-time timer and restores Run button.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - resets run state and buttons
 */
function cleanupWorker() {
  activeAbortController = null;
  // The 1 s ticker misses a run shorter than a second: write the final elapsed time.
  const stE = document.getElementById("stElapsed");
  if (stE && window.__btRunStart) stE.textContent = ((performance.now() - window.__btRunStart) / 1000).toFixed(1) + "s";
  if (activeElapsedTimer) {
    clearInterval(activeElapsedTimer);
    activeElapsedTimer = null;
  }
  resetRunButtons();
}

/**
 * Shows the Run button and hides Cancel.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - toggles #runBtn / #cancelBtn
 */
function resetRunButtons() {
  document.getElementById("runBtn").style.display = "inline-block";
  document.getElementById("cancelBtn").style.display = "none";
}

/**
 * Aborts the in-flight simulate request, stops the timer and resets the UI.
 *
 * Inputs:
 *   none
 * Outputs:
 *   void - aborts fetch, sets status 'Cancelled', logs
 */
function cancelSimulation() {
  if (!activeAbortController && !activeElapsedTimer) return;
  if (activeAbortController) {
    activeAbortController.abort();
    activeAbortController = null;
  }
  if (activeElapsedTimer) {
    clearInterval(activeElapsedTimer);
    activeElapsedTimer = null;
  }
  log("Simulation cancelled by user.", "warn");
  setStatus("ready", "Cancelled");
  setProgress(0);
  resetRunButtons();
}
