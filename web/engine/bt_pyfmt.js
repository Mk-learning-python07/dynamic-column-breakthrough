// Python semantics the web build needs to reproduce the desktop server's behaviour exactly: float()/int()/bool()
// conversion with Python's error messages, format(v, 'g') and repr(). Gated against Python by tests/parity_w2.py.

export class PyError extends Error {
  constructor(type, message) { super(message); this.pyType = type; }
}

const isDict = (x) => x !== null && typeof x === 'object' && !Array.isArray(x);

export function pyTypeName(x) {
  if (x === null || x === undefined) return 'NoneType';
  if (typeof x === 'boolean') return 'bool';
  if (typeof x === 'number') return Number.isInteger(x) ? 'int' : 'float';
  if (typeof x === 'string') return 'str';
  if (Array.isArray(x)) return 'list';
  return 'dict';
}

// repr() of a float: shortest round-trip digits, scientific when exp < -4 or exp >= 16, '.0' for integral values.
export function reprFloat(x) {
  if (Number.isNaN(x)) return 'nan';
  if (!Number.isFinite(x)) return x > 0 ? 'inf' : '-inf';
  if (x === 0) return Object.is(x, -0) ? '-0.0' : '0.0';
  const [mant, expS] = x.toExponential().split('e');
  const exp = Number(expS);
  if (exp < -4 || exp >= 16) {
    const m = mant.includes('.') ? mant : mant;
    return `${m}e${exp < 0 ? '-' : '+'}${String(Math.abs(exp)).padStart(2, '0')}`;
  }
  const digits = mant.replace('-', '').replace('.', '');
  const neg = x < 0 ? '-' : '';
  let s;
  if (exp >= 0) {
    const intPart = digits.slice(0, exp + 1).padEnd(exp + 1, '0');
    const frac = digits.slice(exp + 1);
    s = intPart + '.' + (frac || '0');
  } else {
    s = '0.' + '0'.repeat(-exp - 1) + digits;
  }
  return neg + s;
}

function reprStr(s) {
  const q = s.includes("'") && !s.includes('"') ? '"' : "'";
  let out = q;
  for (const ch of s) {
    const c = ch.codePointAt(0);
    if (ch === '\\') out += '\\\\';
    else if (ch === q) out += '\\' + q;
    else if (ch === '\n') out += '\\n';
    else if (ch === '\r') out += '\\r';
    else if (ch === '\t') out += '\\t';
    else if (c < 0x20 || c === 0x7f) out += '\\x' + c.toString(16).padStart(2, '0');
    else out += ch;
  }
  return out + q;
}

// repr() of a value that came from JSON: JS integers are Python ints (JSON.stringify writes 30.0 as 30).
export function pyRepr(x) {
  if (x === null || x === undefined) return 'None';
  if (x === true) return 'True';
  if (x === false) return 'False';
  if (typeof x === 'number') return Number.isInteger(x) && Math.abs(x) < 1e21 ? String(x) : reprFloat(x);   // as JSON.stringify writes it
  if (typeof x === 'string') return reprStr(x);
  if (Array.isArray(x)) return '[' + x.map(pyRepr).join(', ') + ']';
  return '{' + Object.entries(x).map(([k, v]) => `${reprStr(k)}: ${pyRepr(v)}`).join(', ') + '}';
}

// Round |v| to `sig` significant digits the way Python's correctly rounded formatting does (half-even on exact ties;
// JS toExponential rounds exact ties up). Returns [digitString, exponent].
function sigDigits(v, sig) {
  const a = Math.abs(v);
  let [m, e] = a.toExponential(sig - 1).split('e');
  const probe = a.toExponential(sig + 30);                // an exact binary tie: digit sig+1 is 5, then only zeros
  if (/^\d\.\d*$/.test(probe.split('e')[0]) && /^5(0+)$/.test(probe.split('e')[0].replace('.', '').slice(sig))) {
    const [pm, pe] = probe.split('e');
    const keep = pm.replace('.', '').slice(0, sig);       // truncated digits (round down = half-even when even)
    const last = Number(keep[keep.length - 1]);
    if (last % 2 === 0) { m = keep[0] + (sig > 1 ? '.' + keep.slice(1) : ''); e = pe; }
  }
  return [m.replace('.', ''), Number(e)];
}

// format(v, '.{p}g'): p significant digits (default 6), trailing zeros removed, exponent form when the decimal
// exponent is < -4 or >= p.
export function fmtG(v, p = 6) {
  if (Number.isNaN(v)) return 'nan';
  if (!Number.isFinite(v)) return v > 0 ? 'inf' : '-inf';
  if (p === 0) p = 1;
  if (v === 0) return Object.is(v, -0) ? '-0' : '0';
  const neg = v < 0 ? '-' : '';
  const [d, exp] = sigDigits(v, p);
  if (exp < -4 || exp >= p) {
    const frac = d.slice(1).replace(/0+$/, '');
    return `${neg}${d[0]}${frac ? '.' + frac : ''}e${exp < 0 ? '-' : '+'}${String(Math.abs(exp)).padStart(2, '0')}`;
  }
  let s;
  if (exp >= 0) {
    const ip = d.slice(0, exp + 1), fp = d.slice(exp + 1).replace(/0+$/, '');
    s = ip + (fp ? '.' + fp : '');
  } else {
    s = '0.' + '0'.repeat(-exp - 1) + d.replace(/0+$/, '');
  }
  return neg + s;
}

// format(v, '.{p}e')
export function fmtE(v, p = 6) {
  if (Number.isNaN(v)) return 'nan';
  if (!Number.isFinite(v)) return v > 0 ? 'inf' : '-inf';
  const neg = v < 0 || Object.is(v, -0) ? '-' : '';
  let d, exp;
  if (v === 0) { d = '0'.repeat(p + 1); exp = 0; } else [d, exp] = sigDigits(v, p + 1);
  return `${neg}${d[0]}${p > 0 ? '.' + d.slice(1) : ''}e${exp < 0 ? '-' : '+'}${String(Math.abs(exp)).padStart(2, '0')}`;
}

// format(v, '.{p}f') with Python's correctly rounded half-even on exact ties.
export function fmtF(v, p = 6) {
  if (Number.isNaN(v)) return 'nan';
  if (!Number.isFinite(v)) return v > 0 ? 'inf' : '-inf';
  let s = Math.abs(v).toFixed(p);
  const probe = Math.abs(v).toFixed(Math.min(p + 30, 100));
  const tail = probe.slice(probe.indexOf('.') + 1 + p);
  if (/^5(0*)$/.test(tail)) {
    const trunc = probe.slice(0, probe.indexOf('.') + 1 + p).replace(/\.$/, '');
    const lastDigit = Number(trunc.replace('.', '').slice(-1));
    if (lastDigit % 2 === 0) s = trunc;
  }
  return (v < 0 || Object.is(v, -0) ? '-' : '') + s;
}

const FLOAT_RE = /^[+-]?((\d(_?\d)*)?\.?\d(_?\d)*([eE][+-]?\d(_?\d)*)?|\d(_?\d)*\.([eE][+-]?\d(_?\d)*)?|(inf|infinity|nan))$/i;

// float(x) as Python does it, including its TypeError/ValueError messages.
export function pyFloat(x) {
  if (typeof x === 'number') return x;
  if (typeof x === 'boolean') return x ? 1 : 0;
  if (typeof x === 'string') {
    const s = x.trim();
    if (s && FLOAT_RE.test(s)) {
      const low = s.toLowerCase().replace(/^[+]/, '');
      if (/^-?(inf|infinity)$/.test(low)) return low.startsWith('-') ? -Infinity : Infinity;
      if (/^-?nan$/.test(low)) return NaN;
      return Number(s.replace(/_/g, ''));
    }
    throw new PyError('ValueError', `could not convert string to float: ${pyRepr(x)}`);
  }
  throw new PyError('TypeError', `float() argument must be a string or a real number, not '${pyTypeName(x)}'`);
}

// int(x) as Python does it for the values a JSON body can hold.
export function pyInt(x) {
  if (typeof x === 'boolean') return x ? 1 : 0;
  if (typeof x === 'number') {
    if (Number.isNaN(x)) throw new PyError('ValueError', 'cannot convert float NaN to integer');
    if (!Number.isFinite(x)) throw new PyError('OverflowError', 'cannot convert float infinity to integer');
    return Math.trunc(x);
  }
  if (typeof x === 'string') {
    const s = x.trim();
    if (/^[+-]?\d(_?\d)*$/.test(s)) return Number(s.replace(/_/g, ''));
    throw new PyError('ValueError', `invalid literal for int() with base 10: ${pyRepr(x)}`);
  }
  throw new PyError('TypeError', `int() argument must be a string, a bytes-like object or a real number, not '${pyTypeName(x)}'`);
}

// bool(x): empty string/list/dict, 0 and None are False.
export function pyBool(x) {
  if (x === null || x === undefined) return false;
  if (Array.isArray(x)) return x.length > 0;
  if (isDict(x)) return Object.keys(x).length > 0;
  if (typeof x === 'number') return x !== 0 && !Number.isNaN(x) ? true : Number.isNaN(x);
  return Boolean(x);
}

export function pyKeyError(k) { return new PyError('KeyError', pyRepr(k)); }

// d[k] with Python's KeyError.
export function getKey(d, k) {
  if (!isDict(d) || !(k in d)) throw pyKeyError(k);
  return d[k];
}

export { isDict };
