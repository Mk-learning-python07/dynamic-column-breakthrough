// Canvas chart engine (no third-party library): matplotlib-style ticks and colours, chemical-formula labels,
// automatic legend placement, zoom, probe, pop-out and PNG export.
/**
 * Returns the active UI theme from <html data-theme>; anything but 'light' is dark.
 *
 * Inputs:
 *   none
 * Outputs:
 *   theme : string - 'light' or 'dark'
 */
function currentTheme() {
  return document.documentElement.getAttribute("data-theme") === "light" ? "light" : "dark";
}

/**
 * Reads a CSS custom property from :root, returning fallback if empty or on error.
 *
 * Inputs:
 *   name     : string - Custom property name, e.g. '--chart-fg'
 *   fallback : string - Value if unset
 * Outputs:
 *   value : string - Trimmed property value or fallback
 */
function cssVar(name, fallback) {
  try {
    const v = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
    return v || fallback;
  } catch (e) {
    return fallback;
  }
}

/**
 * Placeholder 3-D surface renderer; always returns null (no 3-D support).
 *
 * Inputs:
 *   none
 * Outputs:
 *   g3 : null - No 3-D geometry
 */
const mp3D = () => null;

const ST0 = {
  fontFamily: "'IBM Plex Mono', ui-monospace, SFMono-Regular, Menlo, monospace",
  labelSize: 12.5,
  labelWeight: "600",
  labelPad: 6,
  titleSize: 13,
  titleWeight: "600",
  titlePad: 8,
  axesLw: 1.2,
  tickLabel: 11,
  tickSize: 5,
  tickWidth: 1.05,
  tickPad: 5,
  lineWidth: 2.3,
  markerSize: 6.5,
  markerEdge: 1.3,
  legendSize: 11,
  refW: 560,
  exportScale: 5
};

/**
 * UI scale factor for a W x H plot relative to ST0.refW (560 px), clamped to
 * [0.95, 3.2]; height counts as 1.55x so short, wide plots don't over-scale.
 *
 * Inputs:
 *   W : number - Plot width, CSS px
 *   H : number - Plot height, CSS px (defaults to W)
 * Outputs:
 *   s : number - Scale applied to fonts, line widths and margins
 */
const mpUi = (W, H) => Math.max(0.95, Math.min(3.2, Math.min(W, (H || W) * 1.55) / ST0.refW));


// Builders pass role names, resolved per draw from CSS tokens (palettes.css).
// Probes 1-3 are z/L 0.25/0.50/0.75; probe4 is the custom position, with its
// own trace-6 so measured T4 points never borrow probe 3's colour.
//
// screen colours follow the palette and theme; print/export always uses the
// fixed --report-* set on white. Hex values are fallbacks only.
const SERIES_ROLES = {
  comp1:    { v: "--trace-1", p: "--report-trace-1", f: "#005AB5" },
  comp2:    { v: "--trace-2", p: "--report-trace-2", f: "#D55E00" },
  flow:     { v: "--trace-1", p: "--report-trace-1", f: "#005AB5" },
  probe1:   { v: "--trace-3", p: "--report-trace-3", f: "#008856" },
  probe2:   { v: "--trace-4", p: "--report-trace-4", f: "#882255" },
  probe3:   { v: "--trace-5", p: "--report-trace-5", f: "#B45309" },
  probe4:   { v: "--trace-6", p: "--report-trace-6", f: "#5B4BB0" },
  pressure: { v: "--text-primary", p: "--report-chart-axis", f: "#334155" },
  velocity: { v: "--text-primary", p: "--report-chart-axis", f: "#334155" },
  wall:     { v: "--text-primary", p: "--report-chart-axis", f: "#334155" },
  reference:{ v: "--chart-reference", p: "--report-chart-guide", f: "#64748B" },
  ambient:  { v: "--chart-reference", p: "--report-chart-guide", f: "#64748B" },
  exp:      { v: "--trace-measured", p: "--report-measured", f: "#0F172A" }
};


/**
 * Resolves a series color: a SERIES_ROLES name maps to its print, light or dark
 * value; any other string is returned unchanged as a literal color.
 *
 * Inputs:
 *   c     : string - Role name or literal CSS color
 *   print : boolean - Use the print palette
 * Outputs:
 *   color : string|null - CSS color, or null if c is empty
 */
// Accessible palette: colour is never the only cue. Each series role gets its
// own line style and each measured series its own marker shape, on screen and
// in exports. Other palettes keep the builders' styles (solid / dashed, circles).
const A11Y_STYLE = {
  comp1:  { d: null,      m: "circle" },
  flow:   { d: null,      m: "circle" },
  comp2:  { d: "dashed",  m: "square" },
  probe1: { d: null,      m: "circle" },
  probe2: { d: "dashed",  m: "square" },
  probe3: { d: "dotted",  m: "triangle" },
  probe4: { d: "dashdot", m: "diamond" }
};

/** True while the accessible palette is selected. */
function mpA11y() {
  return document.documentElement.getAttribute("data-palette") === "access";
}

/**
 * Resolves a line's dash name and marker shape.
 *
 * Inputs:
 *   L : object - plot line {color: role, dash?: "dashed"|"dotted"}
 * Outputs:
 *   style : object - {d: dash name or null, m: marker shape}
 */
function mpStyle(L) {
  const a = mpA11y() ? A11Y_STYLE[L.color] : null;
  return a ? { d: a.d, m: a.m } : { d: L.dash || null, m: "circle" };
}

/**
 * Canvas dash array for a dash name at line width w (round caps assumed).
 */
function mpDash(name, w) {
  if (name === "dashed") return [ 3.2 * w, 2.2 * w ];
  if (name === "dotted") return [ 0.1 * w, 2.3 * w ];
  if (name === "dashdot") return [ 4.6 * w, 2.1 * w, 0.1 * w, 2.1 * w ];
  return [];
}

/**
 * Traces a marker path of the given shape centred on (x, y); caller fills/strokes.
 * Shapes are sized to read as the same weight as a circle of radius r.
 */
function mpMarker(ctx, shape, x, y, r) {
  ctx.beginPath();
  if (shape === "square") {
    const a = r * 0.9;
    ctx.rect(x - a, y - a, 2 * a, 2 * a);
  } else if (shape === "triangle") {
    const R = r * 1.3;
    ctx.moveTo(x, y - R);
    ctx.lineTo(x + R * 0.866, y + R * 0.5);
    ctx.lineTo(x - R * 0.866, y + R * 0.5);
    ctx.closePath();
  } else if (shape === "diamond") {
    const R = r * 1.3;
    ctx.moveTo(x, y - R);
    ctx.lineTo(x + R, y);
    ctx.lineTo(x, y + R);
    ctx.lineTo(x - R, y);
    ctx.closePath();
  } else {
    ctx.arc(x, y, r, 0, 6.2832);
  }
}

function mpColor(c, print) {
  if (!c) return null;
  const role = SERIES_ROLES[c];
  // Literal colors pass straight through so a builder handing a hex still works.
  if (!role) return c;
  return cssVar(print ? role.p : role.v, role.f);
}

/**
 * Returns chart colors (bg, halo, fg, edge, guide, default series) for print
 * (white page, black ink) or the current theme, read from CSS vars per draw.
 *
 * Inputs:
 *   print : boolean - Return the print/export palette
 * Outputs:
 *   C : object - {print, bg, halo, fg, edge, guide, series[6]}
 */
function mpPalette(print) {
  const tr = pre => [ 1, 2, 3, 4, 5 ].map(n => cssVar(`--${pre}trace-${n}`, "#334155"));
  if (print) {
    const axis = cssVar("--report-chart-axis", "#334155");
    return {
      print: true,
      bg: cssVar("--report-chart-bg", "#ffffff"),
      halo: cssVar("--report-chart-bg", "#ffffff"),
      fg: axis,
      edge: axis,
      guide: cssVar("--report-chart-guide", "#64748B"),
      series: tr("report-").concat(cssVar("--report-measured", "#0F172A"))
    };
  }
  return {
    print: false,
    bg: "rgba(0,0,0,0)",
    halo: cssVar("--chart-halo", "#ffffff"),
    fg: cssVar("--chart-fg", "#334155"),
    edge: cssVar("--chart-edge", "#8B9BB0"),
    guide: cssVar("--chart-guide", "#64748B"),
    series: tr("").concat(cssVar("--trace-measured", "#0F172A"))
  };
}

/**
 * Viridis colormap: linear interpolation between 10 stops; t clamped to [0, 1].
 *
 * Inputs:
 *   t : number - Normalised value, 0..1
 * Outputs:
 *   rgb : number[] [3] - Unrounded R, G, B in 0..255
 */
function viridis(t) {
  t = t < 0 ? 0 : t > 1 ? 1 : t;
  const st = [ [ 68, 1, 84 ], [ 72, 40, 120 ], [ 62, 74, 137 ], [ 49, 104, 142 ], [ 38, 130, 142 ], [ 31, 158, 137 ], [ 53, 183, 121 ], [ 109, 205, 89 ], [ 180, 222, 44 ], [ 253, 231, 37 ] ];
  const g = t * (st.length - 1), i = Math.min(st.length - 2, Math.floor(g)), f = g - i;
  const a = st[i], b = st[i + 1];
  return [ a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f, a[2] + (b[2] - a[2]) * f ];
}

/**
 * Returns 'nice' linear tick values (1/2/5 x 10^n step) covering [lo, hi] with
 * about 'want' intervals.
 *
 * Inputs:
 *   lo   : number - Axis minimum
 *   hi   : number - Axis maximum
 *   want : number - Target interval count (default 6)
 * Outputs:
 *   ticks : number[] - Tick values within [lo, hi]; [lo] if span <= 0
 */
function mpTicks(lo, hi, want) {
  const span = hi - lo;
  if (!(span > 0)) return [ lo ];
  const raw = span / (want || 6), m = Math.pow(10, Math.floor(Math.log10(raw)));
  const n = raw / m, step = (n < 1.5 ? 1 : n < 3 ? 2 : n < 7 ? 5 : 10) * m;
  const out = [];
  for (let v = Math.ceil(lo / step) * step; v <= hi + step * 1e-9; v += step) out.push(v);
  return out;
}

/**
 * Formats a tick label: exponential for |v| >= 1e5 or < 1e-3, else fixed with
 * 0-3 decimals chosen from the axis span.
 *
 * Inputs:
 *   v    : number - Tick value
 *   span : number - Axis span, sets decimal places
 * Outputs:
 *   label : string - Formatted label
 */
function mpFmt(v, span) {
  if (v === 0) return "0";
  const a = Math.abs(v);
  if (a >= 1e5 || a < 1e-3) return v.toExponential(1);
  const dp = span >= 50 ? 0 : span >= 5 ? 1 : span >= 0.5 ? 2 : 3;
  return v.toFixed(dp);
}

/**
 * Converts _x / _{..} and ^x / ^{..} markup to HTML <sub>/<sup> for tooltips.
 *
 * Inputs:
 *   str : string - Label with sub/superscript markup
 * Outputs:
 *   html : string - HTML string
 */
function mpHtml(str) {
  return String(str == null ? "" : str).replace(/_\{([^}]*)\}/g, "<sub>$1</sub>").replace(/\^\{([^}]*)\}/g, "<sup>$1</sup>").replace(/_([^\s{])/g, "<sub>$1</sub>").replace(/\^([^\s{])/g, "<sup>$1</sup>");
}

/**
 * Splits a label with _x, _{..}, ^x, ^{..} markup into runs of base, sub and sup
 * text for canvas drawing; an unmatched '{' or trailing marker is kept literally.
 *
 * Inputs:
 *   str : string - Label with sub/superscript markup
 * Outputs:
 *   runs : object[] - [{t: text, k: 'base'|'sub'|'sup'}]
 */
function mpParse(str) {
  const out = [];
  let buf = "";
  for (let i = 0; i < str.length; i++) {
    const ch = str[i];
    if (ch === "_" || ch === "^") {
      const kind = ch === "_" ? "sub" : "sup";
      let txt = "";
      if (str[i + 1] === "{") {
        const e = str.indexOf("}", i + 2);
        if (e < 0) {
          buf += ch;
          continue;
        }
        txt = str.slice(i + 2, e);
        i = e;
      } else if (i + 1 < str.length) {
        txt = str[i + 1];
        i++;
      } else {
        buf += ch;
        continue;
      }
      if (buf) {
        out.push({
          t: buf,
          k: "base"
        });
        buf = "";
      }
      out.push({
        t: txt,
        k: kind
      });
    } else buf += ch;
  }
  if (buf) out.push({
    t: buf,
    k: "base"
  });
  return out;
}

const CHEM_ELEMENTS = new Set(("H He Li Be B C N O F Ne Na Mg Al Si P S Cl Ar K Ca Sc Ti V Cr Mn Fe Co Ni Cu Zn " + "Ga Ge As Se Br Kr Rb Sr Y Zr Nb Mo Tc Ru Rh Pd Ag Cd In Sn Sb Te I Xe Cs Ba La Ce Pr Nd Pm Sm Eu Gd Tb Dy Ho " + "Er Tm Yb Lu Hf Ta W Re Os Ir Pt Au Hg Tl Pb Bi Po At Rn Fr Ra Ac Th Pa U Np Pu Am Cm Bk Cf Es Fm Md No Lr Rf " + "Db Sg Bh Hs Mt Ds Rg Cn Nh Fl Mc Lv Ts Og D T").split(" "));

const CHEM_ALIASES = {
  co2: "CO2",
  co: "CO",
  n2: "N2",
  o2: "O2",
  h2: "H2",
  h2o: "H2O",
  ch4: "CH4",
  nh3: "NH3",
  h2s: "H2S",
  so2: "SO2",
  so3: "SO3",
  no: "NO",
  no2: "NO2",
  n2o: "N2O",
  nox: "NOx",
  ar: "Ar",
  he: "He",
  ne: "Ne",
  kr: "Kr",
  xe: "Xe",
  rn: "Rn",
  c2h2: "C2H2",
  c2h4: "C2H4",
  c2h6: "C2H6",
  c3h6: "C3H6",
  c3h8: "C3H8",
  c4h10: "C4H10",
  "n-c4h10": "n-C4H10",
  "i-c4h10": "i-C4H10",
  "iso-c4h10": "i-C4H10",
  c5h12: "C5H12",
  c6h6: "C6H6",
  c6h14: "C6H14",
  c7h8: "C7H8",
  c8h10: "C8H10",
  ch3oh: "CH3OH",
  c2h5oh: "C2H5OH",
  hcooh: "HCOOH",
  ch3cooh: "CH3COOH",
  hcl: "HCl",
  hf: "HF",
  hbr: "HBr",
  hcn: "HCN",
  cos: "COS",
  cs2: "CS2",
  sf6: "SF6",
  cf4: "CF4",
  nf3: "NF3",
  ozone: "O3",
  o3: "O3",
  d2: "D2",
  hd: "HD",
  air: "air",
  water: "H2O",
  steam: "H2O"
};

const CHEM_SUB = "₀₁₂₃₄₅₆₇₈₉";

const CHEM_SUP = {
  0: "⁰",
  1: "¹",
  2: "²",
  3: "³",
  4: "⁴",
  5: "⁵",
  6: "⁶",
  7: "⁷",
  8: "⁸",
  9: "⁹",
  "+": "⁺",
  "-": "⁻"
};

/**
 * Maps ASCII digits to Unicode subscript digits.
 *
 * Inputs:
 *   d : string - Digit string
 * Outputs:
 *   sub : string - Subscript digits
 */
const toSub = d => d.replace(/\d/g, c => CHEM_SUB[+c]);

/**
 * Maps digits and +/- to Unicode superscripts; other chars pass through.
 *
 * Inputs:
 *   t : string - Charge text, e.g. '2+'
 * Outputs:
 *   sup : string - Superscript text
 */
const toSup = t => t.replace(/[0-9+\-]/g, c => CHEM_SUP[c] || c);

/**
 * Formats a gas/formula name with Unicode subscripts (CO2 -> CO₂), charges and
 * prefixes (n-, iso-); applies CHEM_ALIASES; splits on '/'. Non-formulas are
 * returned unchanged (every letter run must be a valid element symbol).
 *
 * Inputs:
 *   raw : string - Species name or formula
 * Outputs:
 *   label : string - Formatted formula or original text
 */
function chem(raw) {
  let name = String(raw == null ? "" : raw).trim();
  if (!name) return "";
  if (name.indexOf("/") > 0) return name.split("/").map(chem).join("/");
  const alias = CHEM_ALIASES[name.toLowerCase()];
  if (alias) name = alias;
  if (/[\u2080-\u2089]/.test(name)) return name;
  let pre = "";
  const mPre = name.match(/^((?:n|i|iso|s|sec|t|tert|neo|cis|trans|o|m|p)-)/i);
  if (mPre) {
    pre = mPre[1];
    name = name.slice(pre.length);
  }
  let charge = "";
  const mCh = name.match(/(\^?)(\d*)([+-])$/);
  if (mCh && name.length > mCh[0].length) {
    const digits = mCh[1] === "^" ? mCh[2] : mCh[2].length > 1 ? mCh[2].slice(-1) : "";
    charge = toSup(digits + mCh[3]);
    name = name.slice(0, name.length - mCh[0].length) + mCh[2].slice(0, mCh[2].length - digits.length);
  }
  const out = [];
  let i = 0, sawElement = false;
  const isDigit = c => c >= "0" && c <= "9";
  while (i < name.length) {
    const c = name[i];
    if (c === "(" || c === ")" || c === "[" || c === "]") {
      out.push(c);
      i++;
      continue;
    }
    if (c === "·" || c === "." || c === "*") {
      out.push("·");
      i++;
      continue;
    }
    if (isDigit(c)) {
      let d = "";
      while (i < name.length && isDigit(name[i])) d += name[i++];
      const prev = out.length ? out[out.length - 1] : "";
      const coeff = out.length === 0 || prev === "·";
      out.push(coeff ? d : toSub(d));
      continue;
    }
    if (/[A-Za-z]/.test(c)) {
      let sym = null;
      const two = name.slice(i, i + 2);
      if (/[A-Z]/.test(c)) {
        if (two.length === 2 && /[a-z]/.test(two[1]) && CHEM_ELEMENTS.has(two)) sym = two; else if (CHEM_ELEMENTS.has(c)) sym = c;
      }
      if (!sym) return String(raw);
      out.push(sym);
      sawElement = true;
      i += sym.length;
      continue;
    }
    return String(raw);
  }
  if (!sawElement) return String(raw);
  return pre + out.join("") + charge;
}

/**
 * Measures the drawn width of a markup label, sub/sup runs at 0.72x size.
 *
 * Inputs:
 *   ctx    : CanvasRenderingContext2D - Target context (font is modified)
 *   str    : string - Markup label
 *   fontOf : function - size -> CSS font string
 *   sz     : number - Base font size, px
 * Outputs:
 *   w : number - Width in px
 */
function mpTextWidth(ctx, str, fontOf, sz) {
  const runs = mpParse(str);
  let w = 0;
  runs.forEach(r => {
    ctx.font = fontOf(r.k === "base" ? sz : sz * 0.72);
    w += ctx.measureText(r.t).width;
  });
  return w;
}

/**
 * Draws a markup label with sub/sup runs offset (+0.22 / -0.38 of size) and
 * left/center/right alignment computed from the full measured width.
 *
 * Inputs:
 *   ctx    : CanvasRenderingContext2D - Target context
 *   str    : string - Markup label
 *   x      : number - Anchor x, px
 *   y      : number - Baseline y, px
 *   align  : string - 'left'|'center'|'right'
 *   fontOf : function - size -> CSS font string
 *   sz     : number - Base font size, px
 * Outputs:
 *   w : number - Drawn width in px
 */
function mpText(ctx, str, x, y, align, fontOf, sz) {
  const runs = mpParse(str);
  const w = mpTextWidth(ctx, str, fontOf, sz);
  let cx = align === "center" ? x - w / 2 : align === "right" ? x - w : x;
  runs.forEach(r => {
    const small = r.k !== "base";
    ctx.font = fontOf(small ? sz * 0.72 : sz);
    const dy = r.k === "sub" ? sz * 0.22 : r.k === "sup" ? -sz * 0.38 : 0;
    ctx.textAlign = "left";
    ctx.fillText(r.t, cx, y + dy);
    cx += ctx.measureText(r.t).width;
  });
  return w;
}

/**
 * Builds legend entries from labelled spec.lines (color, dash, marker-only,
 * hollow) followed by labelled guides drawn in the guide color.
 *
 * Inputs:
 *   spec : object - Plot spec {lines[], guides[]}
 *   C    : object - Palette from mpPalette()
 * Outputs:
 *   items : object[] - [{t: label, c: color, d: dash, m?: marker-only, hollow?}]
 */
function mpLegendItems(spec, C) {
  return (spec.lines || []).filter(l => l.label).map((l, k) => ({
    t: l.label,
    c: mpColor(l.color, C.print) || C.series[k % C.series.length],
    d: mpStyle(l).d,
    shape: mpStyle(l).m,
    role: l.color,
    m: !!l.noLine,
    hollow: !!l.hollow
  })).concat((spec.guides || []).filter(g => g.label).map(g => ({
    t: g.label,
    c: C.guide,
    d: g.dash || "dashed",
    guide: true
  })));
}

/**
 * Renders a 2-D plot (optional log-x, viridis heat-map image with colorbar,
 * guides, lines, markers, hover crosshair, box-zoom band, ticks, labels, legend).
 * Print mode uses the print palette, shows the title and a legend band on top.
 *
 * Inputs:
 *   ctx  : CanvasRenderingContext2D - Target context, already DPR-scaled
 *   W    : number - Width, CSS px
 *   H    : number - Height, CSS px
 *   spec : object - Plot spec {lines, guides, image, xlabel, ylabel, ...}
 *   view : object - Visible ranges {xr:[x0,x1], yr:[y0,y1]}
 *   opts : object - {print, big, hover, band}
 * Outputs:
 *   geom : object - {ML, MT, pw, ph, X, Y, Xi, Yi, fx, ifx, LG} plot-area mapping
 */
function mpDraw(ctx, W, H, spec, view, opts) {
  opts = opts || {};
  const print = !!opts.print, C = mpPalette(print), ST = ST0, s = mpUi(W, H);
  const hasImg = !!spec.image;
  const FONT = (w, sz) => (w ? w + " " : "") + (sz * s).toFixed(2) + "px " + ST.fontFamily;
  const [x0, x1] = view.xr, [y0, y1] = view.yr;
  const LG = !!spec.xLog && x0 > 0 && x1 > 0;
  const fx = LG ? v => Math.log10(Math.max(v, 1e-300)) : v => v;
  const ifx = LG ? u => Math.pow(10, u) : u => u;
  const fx0 = fx(x0), fx1 = fx(x1);
  ctx.save();
  ctx.fillStyle = C.bg;
  ctx.fillRect(0, 0, W, H);
  ctx.textBaseline = "alphabetic";
  const nTx = W < 340 ? 4 : W < 620 ? 5 : 7;
  let tx, txLab;
  if (LG) {
    tx = [];
    const e0 = Math.floor(fx0), e1 = Math.ceil(fx1), dec = e1 - e0;
    const mult = dec <= 2 ? [ 1, 2, 5 ] : dec <= 5 ? [ 1, 3 ] : [ 1 ];
    for (let e = e0; e <= e1; e++) mult.forEach(m => {
      const v = m * Math.pow(10, e);
      if (v >= x0 * 0.999 && v <= x1 * 1.001) tx.push(v);
    });
    tx.sort((a, b) => a - b);
    txLab = tx.map(v => v >= 0.01 && v < 1e4 ? String(+v.toPrecision(3)) : v.toExponential(0));
  } else {
    tx = mpTicks(x0, x1, nTx);
    txLab = tx.map(v => mpFmt(v, x1 - x0));
  }
  const ty = mpTicks(y0, y1, H < 260 ? 4 : 6);
  const tyLab = ty.map(v => mpFmt(v, y1 - y0));
  ctx.font = FONT("", ST.tickLabel);
  const wY = tyLab.reduce((m, t) => Math.max(m, ctx.measureText(t).width), 0);
  const wXlast = txLab.length ? ctx.measureText(txLab[txLab.length - 1]).width : 0;
  const tickH = ST.tickLabel * s;
  const labH = ST.labelSize * s * 1.2;
  const pad = 4 * s;
  let cbW = 0, cbGap = 0, wCb = 0, cbTitleH = 0;
  if (hasImg) {
    cbW = 12 * s;
    cbGap = 10 * s;
    ctx.font = FONT("", ST.tickLabel * 0.92);
    wCb = mpTicks(spec.image.low, spec.image.high, 5).reduce((m, v) => Math.max(m, ctx.measureText(mpFmt(v, spec.image.high - spec.image.low)).width), 0);
    cbTitleH = spec.image.cbTitle ? ST.legendSize * s * 2.0 : 0;
  }
  const showTitle = !!(spec.title && (print || opts.big));
  const ML = labH + ST.labelPad * s + wY + ST.tickPad * s + pad;
  const MB = tickH + ST.tickPad * s + ST.labelPad * s + labH + pad;
  let MT = (showTitle ? ST.titleSize * s * 1.45 + ST.titlePad * s : 10 * s) + pad;
  let MR = hasImg ? cbGap + cbW + 6 * s + wCb + cbTitleH + pad : Math.max(10 * s, wXlast / 2 + pad);
  const LEGEND = mpLegendItems(spec, C);
  // spec.legendOut === "right": legend in the right margin, outside the axes,
  // provided the plot keeps at least 55 % of the width; otherwise placed inside.
  let legOut = null;
  if (spec.legendOut === "right" && LEGEND.length && !hasImg) {
    const fs = ST.legendSize * s, hl = 2.2 * fs, gap = 0.7 * fs, row = fs * 1.55, gapOut = 14 * s;
    const legFont = sz => FONT("", sz / s);
    const bw = hl + gap + LEGEND.reduce((m, l) => Math.max(m, mpTextWidth(ctx, l.t, legFont, fs)), 0);
    if (W - ML - MR - bw - gapOut >= 0.55 * W) {
      legOut = { fs, hl, gap, row, legFont, gapOut };
      MR += bw + gapOut;
    }
  }
  const pw = Math.max(20, W - ML - MR);
  let ph = Math.max(20, H - MT - MB);
  let legBand = null;
  if (print && LEGEND.length && !legOut) {
    const fs = ST.legendSize * s, hl = 2.2 * fs, gap = 0.7 * fs, row = fs * 1.62, padX = 16 * s;
    const legFont = sz => FONT("", sz / s);
    const items = LEGEND.map(l => ({
      l,
      w: hl + gap + mpTextWidth(ctx, l.t, legFont, fs)
    }));
    const rows = [];
    let cur = [], curW = 0;
    items.forEach(it => {
      const add = cur.length ? padX : 0;
      if (cur.length && curW + add + it.w > pw) {
        rows.push({ items: cur, w: curW });
        cur = [];
        curW = 0;
      }
      curW += (cur.length ? padX : 0) + it.w;
      cur.push(it);
    });
    if (cur.length) rows.push({ items: cur, w: curW });
    const bandH = rows.length * row + 7 * s;
    // Print legend becomes a band above the plot only if it takes < 45% of the
    // plot height; otherwise the in-plot legend box is used.
    if (bandH < ph * 0.45) {
      legBand = { rows, fs, hl, gap, row, padX, legFont, top: MT, h: bandH };
      MT += bandH;
      ph = Math.max(20, H - MT - MB);
    }
  }
  const X = v => ML + (fx(v) - fx0) / (fx1 - fx0 || 1) * pw;
  const Y = v => MT + ph - (v - y0) / (y1 - y0 || 1) * ph;
  const Xi = px => ifx(fx0 + (px - ML) / pw * (fx1 - fx0));
  const Yi = py => y0 + (MT + ph - py) / ph * (y1 - y0);
  if (hasImg) {
    const im = spec.image, nY = im.z.length, nX = im.z[0].length;
    const dsc = ctx.getTransform ? ctx.getTransform().a || 1 : 1;
    const pxw = Math.max(1, Math.round(pw * dsc)), pxh = Math.max(1, Math.round(ph * dsc));
    const id = ctx.createImageData(pxw, pxh), D = id.data;
    const rng = im.high - im.low || 1;
    for (let py = 0; py < pxh; py++) {
      const yv = Yi(MT + (py + 0.5) / dsc);
      const j = Math.round((yv - im.y0) / im.dh * (nY - 1));
      for (let px = 0; px < pxw; px++) {
        const xv = Xi(ML + (px + 0.5) / dsc);
        const i = Math.round((xv - im.x0) / im.dw * (nX - 1));
        const o = (py * pxw + px) * 4;
        if (j < 0 || j >= nY || i < 0 || i >= nX) {
          D[o + 3] = 0;
          continue;
        }
        const v = im.z[j][i];
        if (!isFinite(v)) {
          D[o + 3] = 0;
          continue;
        }
        const c = viridis((v - im.low) / rng);
        D[o] = c[0];
        D[o + 1] = c[1];
        D[o + 2] = c[2];
        D[o + 3] = 255;
      }
    }
    ctx.save();
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.putImageData(id, Math.round(ML * dsc), Math.round(MT * dsc));
    ctx.restore();
  }
  ctx.save();
  ctx.beginPath();
  ctx.rect(ML, MT, pw, ph);
  ctx.clip();
  ctx.lineCap = "round";
  ctx.lineJoin = "round";
  const LW = ST.lineWidth * s;
  (spec.guides || []).forEach(g => {
    ctx.strokeStyle = C.guide;
    ctx.lineWidth = LW * 0.7;
    ctx.setLineDash(g.dash === "dotted" ? [ 1.5 * LW, 2 * LW ] : [ 3.5 * LW, 2.5 * LW ]);
    ctx.beginPath();
    for (let i = 0; i < g.x.length; i++) {
      const px = X(g.x[i]), py = Y(g.y[i]);
      i ? ctx.lineTo(px, py) : ctx.moveTo(px, py);
    }
    ctx.stroke();
    ctx.setLineDash([]);
  });
  (spec.lines || []).forEach((L, k) => {
    const col = mpColor(L.color, print) || C.series[k % C.series.length];
    const sty = mpStyle(L), a11y = mpA11y() && !!A11Y_STYLE[L.color];
    if (!L.noLine) {
      ctx.strokeStyle = col;
      ctx.lineWidth = LW * (a11y ? 1.3 : 1);
      ctx.setLineDash(mpDash(sty.d, ctx.lineWidth));
      ctx.beginPath();
      let up = false;
      for (let i = 0; i < L.x.length; i++) {
        if (!isFinite(L.x[i]) || !isFinite(L.y[i])) {
          up = false;
          continue;
        }
        const px = X(L.x[i]), py = Y(L.y[i]);
        if (up) ctx.lineTo(px, py); else {
          ctx.moveTo(px, py);
          up = true;
        }
      }
      ctx.stroke();
      ctx.setLineDash([]);
    }
    if (L.markers) {


      // Measured points overlay a model curve, so they are drawn OPEN (page-color fill,
      // series-color ring). Dense logs (thousands of rows) are thinned in SCREEN space:
      // a marker is skipped while it sits within 2.5 diameters of the last one drawn,
      // so the model line shows between markers at any zoom. Data are untouched.
      const hollow = !!L.hollow;
      const r = ST.markerSize * s * (hollow ? 0.40 : 0.5) * (a11y ? 1.2 : 1);
      const gap2 = (5 * r) * (5 * r);
      ctx.lineWidth = ST.markerEdge * s * (hollow ? 1.15 : 1);
      ctx.fillStyle = hollow ? C.halo : col;
      ctx.strokeStyle = hollow ? col : C.halo;
      let lx = -1e9, ly = -1e9;
      for (let i = 0; i < L.x.length; i++) {
        if (!isFinite(L.y[i])) continue;
        const px = X(L.x[i]), py = Y(L.y[i]);
        if ((px - lx) * (px - lx) + (py - ly) * (py - ly) < gap2) continue;
        lx = px;
        ly = py;
        mpMarker(ctx, sty.m, px, py, r);
        ctx.fill();
        ctx.stroke();
      }
    }
  });
  if (opts.hover && !print) {
    const hx = X(opts.hover.x), hy = Y(opts.hover.y);
    ctx.strokeStyle = C.fg;
    ctx.globalAlpha = 0.5;
    ctx.lineWidth = ST.tickWidth * s;
    ctx.setLineDash([ 3 * s, 3 * s ]);
    ctx.beginPath();
    ctx.moveTo(hx, MT);
    ctx.lineTo(hx, MT + ph);
    ctx.moveTo(ML, hy);
    ctx.lineTo(ML + pw, hy);
    ctx.stroke();
    ctx.setLineDash([]);
    ctx.globalAlpha = 1;
    (opts.hover.dots || []).forEach(d => {
      ctx.fillStyle = d.c;
      ctx.beginPath();
      ctx.arc(X(d.x), Y(d.y), ST.markerSize * s * 0.42, 0, 6.2832);
      ctx.fill();
      ctx.strokeStyle = C.halo;
      ctx.lineWidth = ST.markerEdge * s;
      ctx.stroke();
    });
  }
  if (opts.band) {
    const b = opts.band;
    ctx.fillStyle = cssVar("--accent-primary", "#1D4ED8");
    ctx.globalAlpha = 0.18;
    ctx.fillRect(b.x, b.y, b.w, b.h);
    ctx.globalAlpha = 1;
    ctx.strokeStyle = C.fg;
    ctx.lineWidth = ST.tickWidth * s;
    ctx.setLineDash([ 4 * s, 4 * s ]);
    ctx.strokeRect(b.x, b.y, b.w, b.h);
    ctx.setLineDash([]);
  }
  ctx.restore();
  ctx.strokeStyle = C.edge;
  ctx.lineWidth = ST.axesLw * s;
  ctx.strokeRect(ML, MT, pw, ph);
  const tl = ST.tickSize * s;
  ctx.lineWidth = ST.tickWidth * s;
  ctx.font = FONT("", ST.tickLabel);
  ctx.fillStyle = C.fg;
  ctx.textAlign = "center";
  tx.forEach((v, i) => {
    const px = X(v);
    if (px < ML - 0.5 || px > ML + pw + 0.5) return;
    ctx.beginPath();
    ctx.moveTo(px, MT + ph);
    ctx.lineTo(px, MT + ph - tl);
    ctx.moveTo(px, MT);
    ctx.lineTo(px, MT + tl);
    ctx.stroke();
    ctx.fillText(txLab[i], px, MT + ph + ST.tickPad * s + tickH * 0.78);
  });
  ctx.textAlign = "right";
  ty.forEach((v, i) => {
    const py = Y(v);
    if (py < MT - 0.5 || py > MT + ph + 0.5) return;
    ctx.beginPath();
    ctx.moveTo(ML, py);
    ctx.lineTo(ML + tl, py);
    ctx.moveTo(ML + pw, py);
    ctx.lineTo(ML + pw - tl, py);
    ctx.stroke();
    ctx.fillText(tyLab[i], ML - ST.tickPad * s, py + tickH * 0.35);
  });
  const fontOf = w => sz => FONT(w, sz / s);
  const fitSz = (text, maxW, base, w) => {
    let sz = base * s, f = fontOf(w);
    while (mpTextWidth(ctx, text, f, sz) > maxW && sz > base * s * 0.6) sz -= base * s * 0.05;
    return sz;
  };
  if (spec.xlabel) {
    const f = fontOf(ST.labelWeight);
    mpText(ctx, spec.xlabel, ML + pw / 2, H - pad - ST.labelSize * s * 0.28, "center", f, fitSz(spec.xlabel, pw, ST.labelSize, ST.labelWeight));
  }
  if (spec.ylabel) {
    const f = fontOf(ST.labelWeight);
    ctx.save();
    ctx.translate(pad + ST.labelSize * s * 0.92, MT + ph / 2);
    ctx.rotate(-Math.PI / 2);
    mpText(ctx, spec.ylabel, 0, 0, "center", f, fitSz(spec.ylabel, ph, ST.labelSize, ST.labelWeight));
    ctx.restore();
  }
  if (showTitle) {
    const f = fontOf(ST.titleWeight);
    mpText(ctx, spec.title, ML + pw / 2, (legBand ? legBand.top : MT) - ST.titlePad * s * 0.5, "center", f, fitSz(spec.title, pw, ST.titleSize, ST.titleWeight));
  }
  if (hasImg) {
    const im = spec.image, cbX = ML + pw + cbGap, cbY = MT, cbH = ph;
    for (let i = 0; i < cbH; i++) {
      const c = viridis(1 - i / cbH);
      ctx.fillStyle = "rgb(" + (c[0] | 0) + "," + (c[1] | 0) + "," + (c[2] | 0) + ")";
      ctx.fillRect(cbX, cbY + i, cbW, 1.25);
    }
    ctx.strokeStyle = C.edge;
    ctx.lineWidth = ST.axesLw * s;
    ctx.strokeRect(cbX, cbY, cbW, cbH);
    ctx.font = FONT("", ST.tickLabel * 0.92);
    ctx.fillStyle = C.fg;
    ctx.textAlign = "left";
    ctx.lineWidth = ST.tickWidth * s;
    mpTicks(im.low, im.high, 5).forEach(v => {
      const py = cbY + cbH * (1 - (v - im.low) / (im.high - im.low || 1));
      if (py < cbY - 1 || py > cbY + cbH + 1) return;
      ctx.beginPath();
      ctx.moveTo(cbX + cbW, py);
      ctx.lineTo(cbX + cbW - tl * 0.8, py);
      ctx.stroke();
      ctx.fillText(mpFmt(v, im.high - im.low), cbX + cbW + 5 * s, py + tickH * 0.32);
    });
    if (im.cbTitle) {
      ctx.save();
      ctx.translate(cbX + cbW + 6 * s + wCb + cbTitleH * 0.5, cbY + cbH / 2);
      ctx.rotate(Math.PI / 2);
      mpText(ctx, im.cbTitle, 0, 0, "center", fontOf(ST.labelWeight), fitSz(im.cbTitle, cbH, ST.legendSize, ST.labelWeight));
      ctx.restore();
    }
  }
  const leg = LEGEND;
  const mpLegEntry = (l, lx, yy, hl, gap, fs, legFont, LWl) => {
    if (l.m) {

      // Match the open-marker style used on the plot itself.
      const hollow = !!l.hollow;
      mpMarker(ctx, l.shape, lx + hl / 2, yy, ST.markerSize * s * (hollow ? 0.40 : 0.5) * (mpA11y() ? 1.2 : 1));
      if (hollow) {
        ctx.fillStyle = C.halo;
        ctx.fill();
        ctx.strokeStyle = l.c;
        ctx.lineWidth = ST.markerEdge * s * 1.15;
        ctx.stroke();
      } else {
        ctx.fillStyle = l.c;
        ctx.fill();
      }
    } else {
      ctx.strokeStyle = l.c;
      ctx.lineWidth = LWl * (mpA11y() && A11Y_STYLE[l.role] ? 1.3 : 1);
      ctx.lineCap = "round";
      ctx.setLineDash(l.d === "dotted" && !mpA11y() ? [ 1.5 * LWl, 2 * LWl ] : mpDash(l.d, ctx.lineWidth));
      ctx.beginPath();
      ctx.moveTo(lx, yy);
      ctx.lineTo(lx + hl, yy);
      ctx.stroke();
      ctx.setLineDash([]);
    }
    ctx.fillStyle = C.fg;
    mpText(ctx, l.t, lx + hl + gap, yy + fs * 0.35, "left", legFont, fs);
  };
  if (legBand) {
    legBand.rows.forEach((r, ri) => {
      let lx = ML + Math.max(0, (pw - r.w) / 2);
      const yy = legBand.top + legBand.row * (ri + 0.5);
      r.items.forEach(it => {
        mpLegEntry(it.l, lx, yy, legBand.hl, legBand.gap, legBand.fs, legBand.legFont, LW);
        lx += it.w + legBand.padX;
      });
    });
  } else if (legOut) {
    const lx = ML + pw + legOut.gapOut;
    leg.forEach((l, i) => {
      mpLegEntry(l, lx, MT + legOut.row * (i + 0.5), legOut.hl, legOut.gap, legOut.fs, legOut.legFont, LW);
    });
  } else if (leg.length) {
    const fs = ST.legendSize * s, hl = 2.2 * fs, gap = 0.7 * fs, row = fs * 1.55;
    const legFont = sz => FONT("", sz / s);
    let wMax = 0;
    leg.forEach(l => wMax = Math.max(wMax, mpTextWidth(ctx, l.t, legFont, fs)));
    const bw = hl + gap + wMax, bh = leg.length * row;
    const m = 10 * s, pd = 6 * s;
    const xl = ML + m, xr = ML + pw - bw - m, xc = ML + (pw - bw) / 2;
    const yt = MT + m, yb = MT + ph - bh - m, yc = MT + (ph - bh) / 2;
    // Candidate order and scoring follow matplotlib's loc="best": data vertices
    // inside the box plus line segments crossing it; the first minimum wins.
    let cands = [ [ "top_right", xr, yt ], [ "top_left", xl, yt ], [ "bottom_left", xl, yb ], [ "bottom_right", xr, yb ],
      [ "center_right", xr, yc ], [ "center_left", xl, yc ], [ "bottom_center", xc, yb ], [ "top_center", xc, yt ],
      [ "center", xc, yc ] ].map(([ k, x, y ]) => ({ k, x, y }));
    if (spec.legendLoc) cands = cands.filter(c => c.k === spec.legendLoc).concat(cands.filter(c => c.k !== spec.legendLoc));
    const polys = [], pts = [];
    (spec.lines || []).forEach(L => {
      const st = Math.max(1, Math.floor(L.x.length / 1500));
      let cur = [];
      for (let i = 0; i < L.x.length; i += st) {
        if (!isFinite(L.x[i]) || !isFinite(L.y[i])) {
          if (cur.length > 1) polys.push(cur);
          cur = [];
          continue;
        }
        const q = [ X(L.x[i]), Y(L.y[i]) ];
        pts.push(q);
        if (!L.noLine) cur.push(q);
      }
      if (cur.length > 1) polys.push(cur);
    });
    (spec.guides || []).forEach(g => {
      if (g.x && g.x.length > 1) polys.push(g.x.map((v, i) => [ X(v), Y(g.y[i]) ]));
    });
    const segHit = (a, b, r) => {
      let t0 = 0, t1 = 1;
      const dx = b[0] - a[0], dy = b[1] - a[1];
      const p = [ -dx, dx, -dy, dy ], q = [ a[0] - r[0], r[2] - a[0], a[1] - r[1], r[3] - a[1] ];
      for (let i = 0; i < 4; i++) {
        if (p[i] === 0) {
          if (q[i] < 0) return false;
        } else {
          const t = q[i] / p[i];
          if (p[i] < 0) {
            if (t > t1) return false;
            if (t > t0) t0 = t;
          } else {
            if (t < t0) return false;
            if (t < t1) t1 = t;
          }
        }
      }
      return true;
    };
    const badness = c => {
      const r = [ c.x - pd, c.y - pd, c.x + bw + pd, c.y + bh + pd ];
      let n = 0;
      for (const q of pts) if (q[0] >= r[0] && q[0] <= r[2] && q[1] >= r[1] && q[1] <= r[3]) n++;
      for (const P of polys) for (let i = 1; i < P.length; i++) if (segHit(P[i - 1], P[i], r)) n++;
      return n;
    };
    let best = cands[0], bestN = Infinity;
    for (const c of cands) {
      const n = badness(c);
      if (n < bestN) {
        bestN = n;
        best = c;
        if (n === 0) break;
      }
    }
    let lx = Math.max(ML + 4 * s, best.x), ly = Math.max(MT + 4 * s, best.y);
    ctx.globalAlpha = print ? 0.9 : 0.75;
    ctx.fillStyle = C.bg;
    ctx.fillRect(lx - 5 * s, ly - 5 * s, bw + 10 * s, bh + 10 * s);
    ctx.globalAlpha = 1;
    leg.forEach((l, i) => {
      mpLegEntry(l, lx, ly + row * i + row * 0.5, hl, gap, fs, legFont, LW);
    });
  }
  ctx.restore();
  return {
    ML,
    MT,
    pw,
    ph,
    X,
    Y,
    Xi,
    Yi,
    fx,
    ifx,
    LG
  };
}

const MP = {};

/**
 * Creates an interactive canvas chart in holder: toolbar (pan, box zoom, zoom,
 * reset, pop-out, PNG), wheel zoom, drag pan/box, hover tooltip; registers in MP.
 * Keeps the previous zoomed view if specKey and home ranges are unchanged.
 *
 * Inputs:
 *   holder : HTMLElement - Container element; needs an id
 *   spec   : object - Plot spec incl. xr, yr, specKey
 * Outputs:
 *   inst : object - Chart instance {cv, spec, view, home, paint(), geom, ...}
 */
function mpMount(holder, spec) {
  const id = holder.id;
  const old = MP[id];
  const eq = (a, b) => a && b && a[0] === b[0] && a[1] === b[1];
  const sameHome = old && old.home && eq(old.home.xr, spec.xr) && eq(old.home.yr, spec.yr);
  const zoomed = old && old.home && !(eq(old.view.xr, old.home.xr) && eq(old.view.yr, old.home.yr));
  // Keep the user's zoom across re-mounts only if same specKey, same home ranges,
  // and the old view was actually zoomed.
  const keep = old && old.specKey === spec.specKey && sameHome && zoomed ? old.view : null;
  holder.innerHTML = "";
  holder.style.position = "relative";
  holder.classList.add("mp-host");
  const W = Math.max(280, holder.clientWidth || 440);
  const H = spec.height || Math.round(W * (spec.aspect || 0.78));
  const cv = document.createElement("canvas");
  // Backing store at 1.5x device pixel ratio (DPR capped at 3) for crisp lines.
  const dpr = Math.min(3, window.devicePixelRatio || 1) * 1.5;
  cv.width = Math.round(W * dpr);
  cv.height = Math.round(H * dpr);
  cv.style.cssText = "width:100%;height:" + H + "px;display:block;cursor:crosshair;border-radius:6px;";
  holder.appendChild(cv);
  const tip = document.createElement("div");
  tip.className = "mp-tip";
  holder.appendChild(tip);
  const bar = document.createElement("div");
  bar.className = "mp-bar";
  bar.innerHTML = '<button type="button" data-a="pan"  title="Pan (drag)">✜</button>' + '<button type="button" data-a="box"  title="Box zoom">▣</button>' + '<button type="button" data-a="zin"  title="Zoom in">+</button>' + '<button type="button" data-a="zout" title="Zoom out">−</button>' + '<button type="button" data-a="reset" title="Reset view">↺</button>' + '<button type="button" data-a="max"  title="Pop out full screen">⤢</button>' + '<button type="button" data-a="save" title="Save high-resolution PNG">⬇</button>';
  holder.appendChild(bar);
  const inst = {
    holder,
    spec,
    cv,
    tip,
    bar,
    W,
    H,
    dpr,
    specKey: spec.specKey,
    home: {
      xr: spec.xr.slice(),
      yr: spec.yr.slice()
    },
    view: keep || {
      xr: spec.xr.slice(),
      yr: spec.yr.slice()
    },
    mode: "pan",
    hover: null,
    band: null,
    geom: null
  };
  MP[id] = inst;
  inst.rot = old && old.rot && old.specKey === spec.specKey ? old.rot : {
    az: Math.PI * 0.32,
    el: 0.52,
    zoom: 1
  };
  inst.paint = function() {
    const c = cv.getContext("2d");
    c.setTransform(dpr, 0, 0, dpr, 0, 0);
    c.clearRect(0, 0, W, H);
    if (inst.spec.surface3d) {
      inst.g3 = mp3D(c, W, H, inst.spec, inst.rot, {
        hover3: inst.hover3,
        big: !!inst.big
      });
      inst.geom = null;
    } else {
      inst.geom = mpDraw(c, W, H, inst.spec, inst.view, {
        hover: inst.hover,
        band: inst.band,
        big: !!inst.big
      });
    }
  };
  inst.paint();
  const loc = ev => {
    const r = cv.getBoundingClientRect();
    return {
      px: (ev.clientX - r.left) * (W / r.width),
      py: (ev.clientY - r.top) * (H / r.height),
      cx: ev.clientX - r.left,
      cy: ev.clientY - r.top
    };
  };
  const inside = p => inst.spec.surface3d ? true : inst.geom && p.px >= inst.geom.ML && p.px <= inst.geom.ML + inst.geom.pw && p.py >= inst.geom.MT && p.py <= inst.geom.MT + inst.geom.ph;
  bar.addEventListener("click", ev => {
    const b = ev.target.closest("button");
    if (!b) return;
    const a = b.dataset.a;
    if (a === "pan" || a === "box") {
      inst.mode = a;
      bar.querySelectorAll("button").forEach(x => x.classList.toggle("on", x.dataset.a === a));
      cv.style.cursor = a === "box" ? "crosshair" : "grab";
    }
    if (a === "zin" || a === "zout") mpZoom(inst, a === "zin" ? 0.8 : 1.25, null);
    if (a === "reset") {
      if (inst.spec.surface3d) inst.rot = {
        az: Math.PI * 0.32,
        el: 0.52,
        zoom: 1
      }; else inst.view = {
        xr: inst.home.xr.slice(),
        yr: inst.home.yr.slice()
      };
      inst.paint();
    }
    if (a === "max") mpPopout(id);
    if (a === "save") mpExport(id);
  });
  cv.addEventListener("wheel", ev => {
    if (!inst.geom) return;
    ev.preventDefault();
    const p = loc(ev);
    mpZoom(inst, ev.deltaY > 0 ? 1.15 : 0.87, inside(p) ? p : null);
  }, {
    passive: false
  });
  let drag = null;
  cv.addEventListener("mousedown", ev => {
    const p = loc(ev);
    if (!inside(p)) return;
    ev.preventDefault();
    drag = {
      p,
      view: {
        xr: inst.view.xr.slice(),
        yr: inst.view.yr.slice()
      },
      rot: Object.assign({}, inst.rot),
      mode: inst.spec.surface3d ? "rot" : inst.mode
    };
    if (inst.mode === "pan") cv.style.cursor = "grabbing";
  });
  window.addEventListener("mousemove", ev => {
    if (!drag) return;
    const p = loc(ev), g = inst.geom;
    if (drag.mode === "rot") {
      inst.rot.az = drag.rot.az + (p.px - drag.p.px) * 0.012;
      inst.rot.el = Math.max(0.06, Math.min(1.35, drag.rot.el + (p.py - drag.p.py) * 0.006));
      inst.paint();
      return;
    }
    if (drag.mode === "box") {
      inst.band = {
        x: Math.min(drag.p.px, p.px),
        y: Math.min(drag.p.py, p.py),
        w: Math.abs(p.px - drag.p.px),
        h: Math.abs(p.py - drag.p.py)
      };
      inst.paint();
      return;
    }
    const fxn = g.fx, ifxn = g.ifx;
    const ux0 = fxn(drag.view.xr[0]), ux1 = fxn(drag.view.xr[1]);
    const du = (p.px - drag.p.px) / g.pw * (ux1 - ux0);
    const dy = (p.py - drag.p.py) / g.ph * (drag.view.yr[1] - drag.view.yr[0]);
    inst.view = {
      xr: [ ifxn(ux0 - du), ifxn(ux1 - du) ],
      yr: [ drag.view.yr[0] + dy, drag.view.yr[1] + dy ]
    };
    inst.paint();
  });
  window.addEventListener("mouseup", () => {
    if (!drag) return;
    if (drag.mode === "box" && inst.band && inst.band.w > 6 && inst.band.h > 6) {
      const g = inst.geom, b = inst.band;
      inst.view = {
        xr: [ g.Xi(b.x), g.Xi(b.x + b.w) ],
        yr: [ g.Yi(b.y + b.h), g.Yi(b.y) ]
      };
    }
    inst.band = null;
    drag = null;
    cv.style.cursor = inst.mode === "box" ? "crosshair" : "grab";
    inst.paint();
  });
  cv.addEventListener("mousemove", ev => {
    if (drag) return;
    const p = loc(ev);
    if (!inside(p)) {
      if (inst.hover) {
        inst.hover = null;
        tip.style.display = "none";
        inst.paint();
      }
      return;
    }
    if (inst.spec.surface3d) {
      const hit = inst.g3 && inst.g3.pick(p.px, p.py);
      inst.hover3 = hit || null;
      inst.paint();
      if (!hit) {
        tip.style.display = "none";
        return;
      }
      const S = inst.spec.surface3d;
      tip.innerHTML = "<b>" + mpHtml(S.xTip || "P") + "</b> " + hit.P.toFixed(4) + "<br><b>" + mpHtml(S.yTip || "y") + "</b> " + hit.y.toFixed(4) + "<br><b>" + mpHtml(S.zTip || "q") + "</b> " + hit.q.toFixed(4);
      tip.style.display = "block";
      const tw0 = tip.offsetWidth, th0 = tip.offsetHeight;
      let lx0 = p.cx + 16, ly0 = p.cy - th0 - 10;
      if (lx0 + tw0 > holder.clientWidth) lx0 = p.cx - tw0 - 16;
      if (ly0 < 0) ly0 = p.cy + 16;
      tip.style.left = Math.max(2, lx0) + "px";
      tip.style.top = Math.max(2, ly0) + "px";
      return;
    }
    const g = inst.geom, xv = g.Xi(p.px), yv = g.Yi(p.py);
    const r = mpProbe(inst.spec, xv, yv);
    inst.hover = {
      x: r.hx !== undefined ? r.hx : xv,
      y: yv,
      dots: r.dots
    };
    inst.paint();
    tip.innerHTML = r.html;
    tip.style.display = "block";
    const tw = tip.offsetWidth, th = tip.offsetHeight;
    let lx = p.cx + 16, ly = p.cy - th - 10;
    if (lx + tw > holder.clientWidth) lx = p.cx - tw - 16;
    if (ly < 0) ly = p.cy + 16;
    tip.style.left = Math.max(2, lx) + "px";
    tip.style.top = Math.max(2, ly) + "px";
    if (inst.spec.onHover) inst.spec.onHover(xv, yv);
  });
  cv.addEventListener("mouseleave", () => {
    inst.hover = null;
    inst.hover3 = null;
    tip.style.display = "none";
    inst.paint();
  });
  if (spec.onClick) cv.addEventListener("click", ev => {
    const p = loc(ev);
    if (!inside(p)) return;
    spec.onClick(inst.geom.Xi(p.px), inst.geom.Yi(p.py));
  });
  cv.style.cursor = "grab";
  bar.querySelector('[data-a="pan"]').classList.add("on");
  return inst;
}

/**
 * Zooms the view by factor k about a cursor point (or centre), in log-x space
 * when the axis is logarithmic; for 3-D specs scales rot.zoom within [0.4, 3].
 *
 * Inputs:
 *   inst : object - Chart instance from mpMount
 *   k    : number - Range factor (<1 zooms in)
 *   at   : object|null - Cursor point {px, py} or null for centre
 * Outputs:
 *   void - updates inst.view and repaints
 */
function mpZoom(inst, k, at) {
  const v = inst.view, g = inst.geom;
  if (inst.spec.surface3d) {
    inst.rot.zoom = Math.max(0.4, Math.min(3, inst.rot.zoom / k));
    inst.paint();
    return;
  }
  const fxn = g.fx, ifxn = g.ifx;
  const u0 = fxn(v.xr[0]), u1 = fxn(v.xr[1]);
  const uc = at ? fxn(g.Xi(at.px)) : (u0 + u1) / 2;
  const cy = at ? g.Yi(at.py) : (v.yr[0] + v.yr[1]) / 2;
  inst.view = {
    xr: [ ifxn(uc + (u0 - uc) * k), ifxn(uc + (u1 - uc) * k) ],
    yr: [ cy + (v.yr[0] - cy) * k, cy + (v.yr[1] - cy) * k ]
  };
  inst.paint();
}

/**
 * Builds tooltip HTML at data point (xv, yv): heat-map cell value, or each line's
 * value at its nearest x plus the first line's 'extra' columns, with hover dots.
 *
 * Inputs:
 *   spec : object - Plot spec
 *   xv   : number - Cursor x, data units
 *   yv   : number - Cursor y, data units
 * Outputs:
 *   probe : object - {html, dots[{x,y,c}], hx?, hy?}
 */
function mpProbe(spec, xv, yv) {
  const C = mpPalette(false);
  const f = (v, n) => isFinite(v) ? v.toFixed(n === undefined ? 4 : n) : " - ";
  if (spec.image) {
    const im = spec.image, nY = im.z.length, nX = im.z[0].length;
    const j = Math.round((yv - im.y0) / im.dh * (nY - 1)), i = Math.round((xv - im.x0) / im.dw * (nX - 1));
    const v = j >= 0 && j < nY && i >= 0 && i < nX ? im.z[j][i] : NaN;
    return {
      html: "<b>" + mpHtml(spec.xTip || spec.xlabel) + "</b> " + f(xv) + "<br><b>" + mpHtml(spec.yTip || spec.ylabel) + "</b> " + f(yv) + "<br><b>" + mpHtml(im.label || "value") + "</b> " + f(v),
      dots: []
    };
  }
  const L0 = (spec.lines || [])[0];
  if (!L0) return {
    html: "",
    dots: []
  };
  let k = 0, best = Infinity;
  for (let i = 0; i < L0.x.length; i++) {
    const d = Math.abs(L0.x[i] - xv);
    if (d < best) {
      best = d;
      k = i;
    }
  }
  const rows = [], dots = [];
  rows.push("<b>" + mpHtml(spec.xTip || spec.xlabel) + "</b> " + f(L0.x[k]));
  (spec.lines || []).forEach((L, n) => {
    const c = mpColor(L.color, false) || C.series[n % C.series.length];
    let li = 0, lbest = Infinity;
    for (let i = 0; i < L.x.length; i++) {
      const d = Math.abs(L.x[i] - xv);
      if (d < lbest) {
        lbest = d;
        li = i;
      }
    }
    rows.push('<span style="color:' + c + '">●</span> ' + mpHtml(L.label || "y") + " = " + f(L.y[li]));
    if (isFinite(L.y[li])) dots.push({
      x: L.x[li],
      y: L.y[li],
      c
    });
  });
  Object.keys(L0.extra || {}).forEach(kk => {
    const v = L0.extra[kk][k];
    if (v !== undefined) rows.push('<span style="opacity:.7">' + kk + "</span> = " + f(v, 3));
  });
  return {
    html: rows.join("<br>"),
    dots,
    hx: L0.x[k],
    hy: isFinite(L0.y[k]) ? L0.y[k] : yv
  };
}

/**
 * Opens a full-screen overlay copy of a chart with the same view, a PNG button
 * and Close (also Escape or backdrop click).
 *
 * Inputs:
 *   holderId : string - id of the source chart holder in MP
 * Outputs:
 *   void - appends .mp-pop overlay and mounts #mp_popout
 */
function mpPopout(holderId) {
  const src = MP[holderId];
  if (!src) return;
  const ov = document.createElement("div");
  ov.className = "mp-pop";
  ov.innerHTML = '<div class="mp-pop-box"><div class="mp-pop-head">' + "<span>" + (src.spec.title || "") + '</span><span class="sp"></span>' + '<button type="button" class="tour-btn" data-a="png">Download PNG</button>' + '<button type="button" class="tour-btn" data-a="close">Close</button></div>' + '<div class="mp-pop-body" id="mp_popout"></div></div>';
  document.body.appendChild(ov);
  const close = () => {
    delete MP["mp_popout"];
    document.body.removeChild(ov);
    document.removeEventListener("keydown", esc);
  };
  const esc = e => {
    if (e.key === "Escape") close();
  };
  document.addEventListener("keydown", esc);
  ov.addEventListener("click", e => {
    const b = e.target.closest("button");
    if (e.target === ov || b && b.dataset.a === "close") return close();
    if (b && b.dataset.a === "png") mpExport("mp_popout", (src.spec.file || holderId) + ".png");
  });
  const host = ov.querySelector("#mp_popout");
  requestAnimationFrame(() => {
    const spec = Object.assign({}, src.spec, {
      height: host.clientHeight,
      aspect: src.spec.aspect
    });
    const inst = mpMount(host, spec);
    inst.big = true;
    inst.view = {
      xr: src.view.xr.slice(),
      yr: src.view.yr.slice()
    };
    if (src.rot) inst.rot = Object.assign({}, src.rot);
    inst.paint();
  });
}

/**
 * Redraws a chart off-screen at ST0.exportScale (5x) with the print palette and
 * downloads it as PNG.
 *
 * Inputs:
 *   holderId : string - id of the chart in MP
 *   filename : string - Download name (default spec.file or id + .png)
 * Outputs:
 *   ok : boolean - false if no chart is registered under holderId
 */
function mpExport(holderId, filename) {
  const inst = MP[holderId];
  if (!inst) return false;
  const k = ST0.exportScale, W = inst.W, H = inst.H;
  const cv = document.createElement("canvas");
  cv.width = Math.round(W * k);
  cv.height = Math.round(H * k);
  const c = cv.getContext("2d");
  c.setTransform(k, 0, 0, k, 0, 0);
  c.imageSmoothingEnabled = false;
  mpDraw(c, W, H, inst.spec, inst.view, {
    print: true,
    big: true
  });
  const name = filename || (inst.spec.file || holderId) + ".png";
  cv.toBlob(b => {
    const a = Object.assign(document.createElement("a"), {
      href: URL.createObjectURL(b),
      download: name
    });
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
  }, "image/png");
  return true;
}
