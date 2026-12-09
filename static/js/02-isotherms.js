// Isotherm models in the browser: q(P,T) and the reduced spreading pressure psi for all thirteen models, affinity
// basis conversion, and IAST / extended-Langmuir mixing. These drive the live previews and the input checks; the
// solve itself uses the engine's copy (bt_engine.py / core/), so any change here must be made there too.
/**
 * Van't Hoff affinity b(T)=b0*exp(-dH/RT), expressed on a bar-pressure basis.
 * kPa scales by 100^n; conc bases divide by (R*T)^n with R in bar*m3 or bar*L per mol/K.
 *
 * Inputs:
 *   b0    : number - Affinity prefactor on the given basis
 *   dH    : number - Energy constant [J/mol] (dH or dU)
 *   basis : string - "bar" | "kPa" | "concM3" | "concL"
 *   T     : number - Temperature [K]
 *   n     : number - Exponent on P that the affinity multiplies
 * Outputs:
 *   b : number - Affinity at T in bar^-n
 */
function affBar(b0, dH, basis, T, n) {
  const bt = b0 * Math.exp(-dH / (R_gas * T));
  if (basis === "bar") return bt;
  if (basis === "kPa") return bt * Math.pow(100, n);
  if (basis === "concM3") return bt / Math.pow(R_BAR_M3 * T, n);
  if (basis === "concL") return bt / Math.pow(R_BAR_L * T, n);
  return bt;
}

// Must match _TOTH_PSI_N in bt_engine.py, or preview and solve diverge.
const TOTH_PSI_N = 80;

// Each model supplies schema, q(P,T,p) and psi(P,T,p); psi = int q dlnP for IAST.
const MODELS = {
  LINEAR: {
    label: "Linear (Henry)",
    schema: [ {
      key: "b0",
      label: "\\(H\\)",
      unit: "mol/kg/bar",
      default: 1.5
    }, {
      key: "dH",
      label: "\\(\\Delta H\\)",
      unit: "J/mol",
      default: 0
    } ],
    q(P, T, p) {
      const H = affBar(p.b0, p.dH, p._basis || "bar", T, 1);
      return H * P;
    },
    psi(P, T, p) {
      const H = affBar(p.b0, p.dH, p._basis || "bar", T, 1);
      return H * P;
    }
  },
  SSL: {
    label: "Langmuir (single-site)",
    schema: [ {
      key: "qs",
      label: "\\(q_s\\)",
      unit: "mol/kg",
      default: 3.0
    }, {
      key: "b0",
      label: "\\(b_0\\)",
      unit: "bar^-1",
      default: 1e-4
    }, {
      key: "dH",
      label: "\\(\\Delta H_b\\)",
      unit: "J/mol",
      default: -30000
    } ],
    q(P, T, p) {
      const b = affBar(p.b0, p.dH, p._basis || "bar", T, 1);
      return p.qs * b * P / (1 + b * P);
    },
    psi(P, T, p) {
      const b = affBar(p.b0, p.dH, p._basis || "bar", T, 1);
      return p.qs * Math.log(1 + b * P);
    }
  },
  DSL: {
    label: "Dual-Site Langmuir (DSL)",
    schema: [ {
      key: "qsb",
      label: "\\(q_{s,b}\\)",
      unit: "mol/kg",
      default: 2.8416
    }, {
      key: "b0",
      label: "\\(b_0\\)",
      unit: "bar^-1",
      default: 2.6226e-5
    }, {
      key: "dHb",
      label: "\\(\\Delta H_b\\)",
      unit: "J/mol",
      default: -33280
    }, {
      key: "qsd",
      label: "\\(q_{s,d}\\)",
      unit: "mol/kg",
      default: 2.1726
    }, {
      key: "d0",
      label: "\\(d_0\\)",
      unit: "bar^-1",
      default: 1.7001e-8
    }, {
      key: "dHd",
      label: "\\(\\Delta H_d\\)",
      unit: "J/mol",
      default: -42211
    } ],
    q(P, T, p) {
      const bs = p._basis || "bar";
      const b = affBar(p.b0, p.dHb, bs, T, 1), d = affBar(p.d0, p.dHd, bs, T, 1);
      return p.qsb * b * P / (1 + b * P) + p.qsd * d * P / (1 + d * P);
    },
    psi(P, T, p) {
      const bs = p._basis || "bar";
      const b = affBar(p.b0, p.dHb, bs, T, 1), d = affBar(p.d0, p.dHd, bs, T, 1);
      return p.qsb * Math.log(1 + b * P) + p.qsd * Math.log(1 + d * P);
    }
  },
  DSLF: {
    label: "Dual-Site Langmuir-Freundlich (DSLF)",
    schema: [ {
      key: "qsb",
      label: "\\(q_{s,b}\\)",
      unit: "mol/kg",
      default: 3.0
    }, {
      key: "b0",
      label: "\\(b_0\\)",
      unit: "bar^-nb",
      default: 5e-4
    }, {
      key: "dHb",
      label: "\\(\\Delta H_b\\)",
      unit: "J/mol",
      default: -32000
    }, {
      key: "nb",
      label: "\\(n_b\\) (heterog.)",
      unit: "-",
      default: 1
    }, {
      key: "qsd",
      label: "\\(q_{s,d}\\)",
      unit: "mol/kg",
      default: 2
    }, {
      key: "d0",
      label: "\\(d_0\\)",
      unit: "bar^-nd",
      default: 1e-5
    }, {
      key: "dHd",
      label: "\\(\\Delta H_d\\)",
      unit: "J/mol",
      default: -24000
    }, {
      key: "nd",
      label: "\\(n_d\\) (heterog.)",
      unit: "-",
      default: 1
    } ],
    q(P, T, p) {
      const bs = p._basis || "bar";
      const b = affBar(p.b0, p.dHb, bs, T, p.nb), d = affBar(p.d0, p.dHd, bs, T, p.nd);
      const Pb = Math.pow(P, p.nb), Pd = Math.pow(P, p.nd);
      return p.qsb * b * Pb / (1 + b * Pb) + p.qsd * d * Pd / (1 + d * Pd);
    },
    psi(P, T, p) {
      const bs = p._basis || "bar";
      const b = affBar(p.b0, p.dHb, bs, T, p.nb), d = affBar(p.d0, p.dHd, bs, T, p.nd);
      const Pb = Math.pow(P, p.nb), Pd = Math.pow(P, p.nd);
      return p.qsb / p.nb * Math.log(1 + b * Pb) + p.qsd / p.nd * Math.log(1 + d * Pd);
    }
  },
  DSBET: {
    label: "Dual-Site BET (DSBET)",
    schema: [ {
      key: "qsb",
      label: "\\(q_b^{sat}\\)",
      unit: "mol/kg",
      default: 3
    }, {
      key: "bS0",
      label: "\\(b_{S,0}\\) (monolayer)",
      unit: "bar^-1",
      default: 1e-3
    }, {
      key: "dHbS",
      label: "\\(\\Delta H_{b,S}\\)",
      unit: "J/mol",
      default: -35000
    }, {
      key: "bL0",
      label: "\\(b_{L,0}\\) (multilayer)",
      unit: "bar^-1",
      default: 1e-5
    }, {
      key: "dHbL",
      label: "\\(\\Delta H_{b,L}\\)",
      unit: "J/mol",
      default: -20000
    }, {
      key: "qsd",
      label: "\\(q_d^{sat}\\)",
      unit: "mol/kg",
      default: 2
    }, {
      key: "dS0",
      label: "\\(d_{S,0}\\) (monolayer)",
      unit: "bar^-1",
      default: 1e-4
    }, {
      key: "dHdS",
      label: "\\(\\Delta H_{d,S}\\)",
      unit: "J/mol",
      default: -25000
    }, {
      key: "dL0",
      label: "\\(d_{L,0}\\) (multilayer)",
      unit: "bar^-1",
      default: 0
    }, {
      key: "dHdL",
      label: "\\(\\Delta H_{d,L}\\)",
      unit: "J/mol",
      default: 0
    } ],
    q(P, T, p) {
      const bs = p._basis || "bar";
      const bS = affBar(p.bS0, p.dHbS, bs, T, 1), bL = affBar(p.bL0, p.dHbL, bs, T, 1);
      const dS = affBar(p.dS0, p.dHdS, bs, T, 1), dL = affBar(p.dL0, p.dHdL, bs, T, 1);
      const site = (qsat, S, L) => {
        const LP = L * P, SP = S * P;
        if (LP >= 1) return NaN;
        const den = (1 - LP) * (1 - LP + SP);
        if (den <= 1e-12) return NaN;
        return qsat * SP / den;
      };
      return site(p.qsb, bS, bL) + site(p.qsd, dS, dL);
    },
    psi(P, T, p) {
      const bs = p._basis || "bar";
      const bS = affBar(p.bS0, p.dHbS, bs, T, 1), bL = affBar(p.bL0, p.dHbL, bs, T, 1);
      const dS = affBar(p.dS0, p.dHdS, bs, T, 1), dL = affBar(p.dL0, p.dHdL, bs, T, 1);
      const site = (qsat, S, L) => {
        const LP = L * P, SP = S * P;
        if (LP >= 1) return NaN;
        return qsat * Math.log((1 - LP + SP) / (1 - LP));
      };
      return site(p.qsb, bS, bL) + site(p.qsd, dS, dL);
    }
  },
  ANTILANG: {
    label: "Anti-Langmuir",
    schema: [ {
      key: "qs",
      label: "\\(q_s\\)",
      unit: "mol/kg",
      default: 3.0
    }, {
      key: "b0",
      label: "\\(b_0\\)",
      unit: "bar^-1",
      default: 0.3
    }, {
      key: "dH",
      label: "\\(\\Delta H_b\\)",
      unit: "J/mol",
      default: 0
    } ],
    q(P, T, p) {
      const b = affBar(p.b0, p.dH, p._basis || "bar", T, 1);
      const bp = b * P;
      if (bp >= 1) return NaN;
      return p.qs * bp / (1 - bp);
    },
    psi(P, T, p) {
      const b = affBar(p.b0, p.dH, p._basis || "bar", T, 1);
      const bp = b * P;
      if (bp >= 1) return NaN;
      return -p.qs * Math.log(1 - bp);
    }
  },
  QUAD: {
    label: "Quadratic",
    schema: [ {
      key: "qs",
      label: "\\(q_s\\)",
      unit: "mol/kg",
      default: 3.0
    }, {
      key: "b0",
      label: "\\(b_1\\)",
      unit: "bar^-1",
      default: 1.0
    }, {
      key: "dH",
      label: "\\(\\Delta H_1\\)",
      unit: "J/mol",
      default: -20000
    }, {
      key: "c0",
      label: "\\(b_2\\)",
      unit: "bar^-2",
      default: 0.3
    }, {
      key: "dH2",
      label: "\\(\\Delta H_2\\)",
      unit: "J/mol",
      default: -25000
    } ],
    q(P, T, p) {
      const bs = p._basis || "bar";
      const b1 = affBar(p.b0, p.dH, bs, T, 1), b2 = affBar(p.c0, p.dH2, bs, T, 2);
      return p.qs * (b1 * P + 2 * b2 * P * P) / (1 + b1 * P + b2 * P * P);
    },
    psi(P, T, p) {
      const bs = p._basis || "bar";
      const b1 = affBar(p.b0, p.dH, bs, T, 1), b2 = affBar(p.c0, p.dH2, bs, T, 2);
      return p.qs * Math.log(1 + b1 * P + b2 * P * P);
    }
  },
  SSLF: {
    label: "Sips / Hill (Langmuir-Freundlich)",
    schema: [ {
      key: "qs",
      label: "\\(q_s\\)",
      unit: "mol/kg",
      default: 3.5
    }, {
      key: "b0",
      label: "\\(b_0\\)",
      unit: "bar^-n",
      default: 5e-4
    }, {
      key: "dH",
      label: "\\(\\Delta H_b\\)",
      unit: "J/mol",
      default: -28000
    }, {
      key: "n",
      label: "\\(n\\) (heterog.)",
      unit: "-",
      default: 1.2
    } ],
    q(P, T, p) {
      const b = affBar(p.b0, p.dH, p._basis || "bar", T, p.n), Pn = Math.pow(P, p.n);
      return p.qs * b * Pn / (1 + b * Pn);
    },
    psi(P, T, p) {
      const b = affBar(p.b0, p.dH, p._basis || "bar", T, p.n), Pn = Math.pow(P, p.n);
      return p.qs / p.n * Math.log(1 + b * Pn);
    }
  },
  TOTH: {
    label: "Toth",
    schema: [ {
      key: "qs",
      label: "\\(q_s\\)",
      unit: "mol/kg",
      default: 5.0
    }, {
      key: "b0",
      label: "\\(b_0\\)",
      unit: "bar^-1",
      default: 1e-3
    }, {
      key: "dH",
      label: "\\(\\Delta H_b\\)",
      unit: "J/mol",
      default: -25000
    }, {
      key: "t",
      label: "\\(t\\) (heterog.)",
      unit: "-",
      default: 0.7
    } ],
    q(P, T, p) {
      const b = affBar(p.b0, p.dH, p._basis || "bar", T, 1);
      return p.qs * b * P / Math.pow(1 + Math.pow(b * P, p.t), 1 / p.t);
    },
    psi(P, T, p) {


      const b = affBar(p.b0, p.dH, p._basis || "bar", T, 1);
      if (!(P > 0)) return 0;
      const n = TOTH_PSI_N;
      // Toth psi has no closed form: Simpson on P'=P*exp(-x) (geometric grid). Keep node
      // count and X rule identical to psi_TOTH in bt_engine.py; uniform grid was ~1% off.
      const X = Math.max(14, Math.log(Math.max(b * P, 1)) + 14);
      const h = X / n;
      let sum = 0;
      for (let i = 0; i <= n; i++) {
        const w = i === 0 || i === n ? 1 : i % 2 ? 4 : 2;
        sum += w * MODELS.TOTH.q(P * Math.exp(-i * h), T, p);
      }
      // Trailing term is the analytic Henry-law tail beyond x = X.
      return h / 3 * sum + MODELS.TOTH.q(P * Math.exp(-X), T, p);
    }
  },
  FREUND: {
    label: "Freundlich",
    schema: [ {
      key: "b0",
      label: "\\(k\\)",
      unit: "mol/kg/bar^n",
      default: 2.0
    }, {
      key: "dH",
      label: "\\(\\Delta H\\)",
      unit: "J/mol",
      default: 0
    }, {
      key: "n",
      label: "\\(n\\)",
      unit: "-",
      default: 0.5
    } ],
    q(P, T, p) {
      const k = affBar(p.b0, p.dH, p._basis || "bar", T, p.n);
      return k * Math.pow(P, p.n);
    },
    psi(P, T, p) {
      const k = affBar(p.b0, p.dH, p._basis || "bar", T, p.n);
      return k / p.n * Math.pow(P, p.n);
    }
  },
  BET: {
    label: "BET (multilayer)",
    schema: [ {
      key: "qs",
      label: "\\(q_m\\) (monolayer)",
      unit: "mol/kg",
      default: 5.0
    }, {
      key: "b0",
      label: "\\(C\\)",
      unit: "-",
      default: 20
    }, {
      key: "dH",
      label: "\\(\\Delta H_c\\)",
      unit: "J/mol",
      default: 0
    }, {
      key: "Ps",
      label: "\\(P_{sat}\\)",
      unit: "bar",
      default: 1.0
    } ],
    q(P, T, p) {
      const C = p.b0;
      const x = P / p.Ps;
      if (x >= 1 || x < 0) return NaN;
      const den = (1 - x) * (1 - x + C * x);
      if (den <= 1e-12) return NaN;
      return p.qs * C * x / den;
    },
    psi(P, T, p) {
      const C = p.b0;
      const x = P / p.Ps;
      if (x >= 1 || x < 0) return NaN;
      return p.qs * Math.log((1 - x + C * x) / (1 - x));
    }
  },
  TYPEV: {
    label: "Type V (Langmuir + Hill step)",
    schema: [ {
      key: "qs",
      label: "\\(q_{s,L}\\) (Langmuir)",
      unit: "mol/kg",
      default: 2.0
    }, {
      key: "b0",
      label: "\\(b_L\\)",
      unit: "bar^-1",
      default: 1.0
    }, {
      key: "dH",
      label: "\\(\\Delta H_L\\)",
      unit: "J/mol",
      default: -20000
    }, {
      key: "qsH",
      label: "\\(q_{s,H}\\) (Hill step)",
      unit: "mol/kg",
      default: 4.0
    }, {
      key: "kH",
      label: "\\(k_H\\)",
      unit: "bar^-n",
      default: 0.8
    }, {
      key: "dHH",
      label: "\\(\\Delta H_H\\)",
      unit: "J/mol",
      default: -30000
    }, {
      key: "nH",
      label: "\\(n_H\\) (cooperativity)",
      unit: "-",
      default: 3.0
    } ],
    q(P, T, p) {
      const bs = p._basis || "bar";
      const bL = affBar(p.b0, p.dH, bs, T, 1), kH = affBar(p.kH, p.dHH, bs, T, p.nH), Pn = Math.pow(P, p.nH);
      return p.qs * bL * P / (1 + bL * P) + p.qsH * kH * Pn / (1 + kH * Pn);
    },
    psi(P, T, p) {
      const bs = p._basis || "bar";
      const bL = affBar(p.b0, p.dH, bs, T, 1), kH = affBar(p.kH, p.dHH, bs, T, p.nH), Pn = Math.pow(P, p.nH);
      return p.qs * Math.log(1 + bL * P) + p.qsH / p.nH * Math.log(1 + kH * Pn);
    }
  },
  SIPSH: {
    label: "Sips + Henry (low-P correction)",
    schema: [ {
      key: "H",
      label: "Henry \\(H\\)",
      unit: "mol/kg/bar",
      default: 0.5
    }, {
      key: "qs",
      label: "\\(q_s\\)",
      unit: "mol/kg",
      default: 3.0
    }, {
      key: "b0",
      label: "\\(b_0\\)",
      unit: "bar^-n",
      default: 5e-4
    }, {
      key: "dH",
      label: "\\(\\Delta H_b\\)",
      unit: "J/mol",
      default: -28000
    }, {
      key: "n",
      label: "\\(n\\)",
      unit: "-",
      default: 1.3
    } ],
    q(P, T, p) {
      const b = affBar(p.b0, p.dH, p._basis || "bar", T, p.n), Pn = Math.pow(P, p.n);
      return p.H * P + p.qs * b * Pn / (1 + b * Pn);
    },
    psi(P, T, p) {
      const b = affBar(p.b0, p.dH, p._basis || "bar", T, p.n), Pn = Math.pow(P, p.n);
      return p.H * P + p.qs / p.n * Math.log(1 + b * Pn);
    }
  }
};


// Pure-component q(P,T) forms for the exported report; b(T)=b_0 exp(-dH/RT).
// bt_engine.py --verify asserts these keys match MODELS exactly.
const MODEL_EQ = {
  LINEAR:   "q^{\\ast} = H\\,P",
  SSL:      "q^{\\ast} = \\dfrac{q_s\\,b\\,P}{1 + b\\,P}",
  DSL:      "q^{\\ast} = \\dfrac{q_{s,b}\\,b\\,P}{1 + b\\,P} + \\dfrac{q_{s,d}\\,d\\,P}{1 + d\\,P}",
  DSLF:     "q^{\\ast} = \\dfrac{q_{s,b}\\,b\\,P^{n_b}}{1 + b\\,P^{n_b}} + \\dfrac{q_{s,d}\\,d\\,P^{n_d}}{1 + d\\,P^{n_d}}",
  DSBET:    "q^{\\ast} = \\dfrac{q_b^{sat}\\,b_S\\,P}{(1 - b_L P)(1 - b_L P + b_S P)} + \\dfrac{q_d^{sat}\\,d_S\\,P}{(1 - d_L P)(1 - d_L P + d_S P)}",
  ANTILANG: "q^{\\ast} = \\dfrac{q_s\\,b\\,P}{1 - b\\,P}",
  QUAD:     "q^{\\ast} = q_s\\,\\dfrac{b_1 P + 2 b_2 P^2}{1 + b_1 P + b_2 P^2}",
  SSLF:     "q^{\\ast} = \\dfrac{q_s\\,b\\,P^{n}}{1 + b\\,P^{n}}",
  TOTH:     "q^{\\ast} = \\dfrac{q_s\\,b\\,P}{\\left[\\,1 + (b P)^{t}\\,\\right]^{1/t}}",
  FREUND:   "q^{\\ast} = k\\,P^{n}",
  BET:      "q^{\\ast} = \\dfrac{q_m\\,C\\,x}{(1 - x)(1 - x + C x)},\\qquad x = P/P_{sat}",
  TYPEV:    "q^{\\ast} = \\dfrac{q_{s,L}\\,b_L\\,P}{1 + b_L P} + \\dfrac{q_{s,H}\\,k_H\\,P^{n_H}}{1 + k_H P^{n_H}}",
  SIPSH:    "q^{\\ast} = H\\,P + \\dfrac{q_s\\,b\\,P^{n}}{1 + b\\,P^{n}}"
};

const MODEL_NOTE = {
  DSBET: "Wilkins et al., Ind. Eng. Chem. Res. (2025). Reduces to DSL when the multilayer constants \\(b_L, d_L \\to 0\\); requires \\(b_L P \\lt 1\\) and \\(d_L P \\lt 1\\).",
  DSLF: "Reduces to DSL when \\(n_b = n_d = 1\\).",
  ANTILANG: "Requires \\(bP \\lt 1\\); the loading diverges as \\(bP \\to 1\\).",
  BET: "Requires \\(0 \\le P \\lt P_{sat}\\).",
  TOTH: "The reduced spreading pressure has no closed form. It is evaluated by Simpson quadrature over 80 panels on a logarithmic substitution, with an analytic Henry-law tail beyond the last node."
};

// Affinity constants per model and their pressure exponent n (number or param key).
const AFF_FIELDS = {
  LINEAR: [ {
    key: "b0",
    n: 1
  } ],
  SSL: [ {
    key: "b0",
    n: 1
  } ],
  DSL: [ {
    key: "b0",
    n: 1
  }, {
    key: "d0",
    n: 1
  } ],
  DSLF: [ {
    key: "b0",
    n: "nb"
  }, {
    key: "d0",
    n: "nd"
  } ],
  DSBET: [ {
    key: "bS0",
    n: 1
  }, {
    key: "bL0",
    n: 1
  }, {
    key: "dS0",
    n: 1
  }, {
    key: "dL0",
    n: 1
  } ],
  ANTILANG: [ {
    key: "b0",
    n: 1
  } ],
  QUAD: [ {
    key: "b0",
    n: 1
  }, {
    key: "c0",
    n: 2
  } ],
  SSLF: [ {
    key: "b0",
    n: "n"
  } ],
  TOTH: [ {
    key: "b0",
    n: 1
  } ],
  FREUND: [ {
    key: "b0",
    n: "n"
  } ],
  BET: [],
  TYPEV: [ {
    key: "b0",
    n: 1
  }, {
    key: "kH",
    n: "nH"
  } ],
  SIPSH: [ {
    key: "b0",
    n: "n"
  } ]
};

/**
 * Convert an affinity-type value from a given basis to the bar basis (no T term).
 *
 * Inputs:
 *   value : number - Value on the source basis
 *   n     : number - Pressure exponent of the constant
 *   basis : string - Source basis: bar | kPa | concM3 | concL
 *   T     : number - Temperature [K] for conc bases
 * Outputs:
 *   barValue : number - Value on bar^-n basis
 */
function toBarBasis(value, n, basis, T) {
  if (basis === "bar") return value;
  if (basis === "kPa") return value * Math.pow(100, n);
  if (basis === "concM3") return value / Math.pow(R_BAR_M3 * T, n);
  if (basis === "concL") return value / Math.pow(R_BAR_L * T, n);
  return value;
}

/**
 * Inverse of toBarBasis: convert a bar-basis affinity value to the target basis.
 *
 * Inputs:
 *   barValue : number - Value on bar^-n basis
 *   n        : number - Pressure exponent of the constant
 *   basis    : string - Target basis: bar | kPa | concM3 | concL
 *   T        : number - Temperature [K] for conc bases
 * Outputs:
 *   value : number - Value on the target basis
 */
function fromBarBasis(barValue, n, basis, T) {
  if (basis === "bar") return barValue;
  if (basis === "kPa") return barValue / Math.pow(100, n);
  if (basis === "concM3") return barValue * Math.pow(R_BAR_M3 * T, n);
  if (basis === "concL") return barValue * Math.pow(R_BAR_L * T, n);
  return barValue;
}

/**
 * Re-express a model's affinity prefactors (per AFF_FIELDS) from one basis to another.
 * Energy constants and capacities are copied unchanged; non-finite values are skipped.
 *
 * Inputs:
 *   model    : string - MODELS key
 *   params   : object - Isotherm parameter map
 *   oldBasis : string - Current basis
 *   newBasis : string - Target basis
 *   T        : number - Reference temperature [K] for conc conversions
 * Outputs:
 *   out : object - New parameter map (shallow copy)
 */
function convertParamsBasis(model, params, oldBasis, newBasis, T) {
  if (oldBasis === newBasis) return {
    ...params
  };
  const out = {
    ...params
  };
  const fields = AFF_FIELDS[model] || [];
  for (const f of fields) {
    const n = typeof f.n === "number" ? f.n : params[f.n] ?? 1;
    const v = params[f.key];
    if (v === undefined || !isFinite(v)) continue;
    const barVal = toBarBasis(v, n, oldBasis, T);
    out[f.key] = fromBarBasis(barVal, n, newBasis, T);
  }
  return out;
}

/**
 * Build a parameter object from the schema defaults of a MODELS entry.
 *
 * Inputs:
 *   k : string - MODELS key
 * Outputs:
 *   params : object - {key: default} for every schema field
 */
function defaultParamsFor(k) {
  const o = {};
  MODELS[k].schema.forEach(f => o[f.key] = f.default);
  return o;
}

/**
 * Solve A x = b: closed-form Cramer for n=2, else Gauss-Jordan with partial pivoting.
 * Zero pivots/determinants are replaced by 1e-14 instead of failing.
 *
 * Inputs:
 *   A : number[][] [n][n] - Coefficient matrix (not mutated)
 *   b : number[] [n] - Right-hand side (not mutated)
 * Outputs:
 *   x : number[] [n] - Solution vector
 */
function solveLinear2x2(A, b) {
  const n = b.length;
  if (n === 2) {
    const det = A[0][0] * A[1][1] - A[0][1] * A[1][0] || 1e-14;
    return [ (b[0] * A[1][1] - b[1] * A[0][1]) / det, (A[0][0] * b[1] - A[1][0] * b[0]) / det ];
  }
  A = A.map(r => r.slice());
  b = b.slice();
  for (let c = 0; c < n; c++) {
    let piv = c;
    for (let r = c + 1; r < n; r++) if (Math.abs(A[r][c]) > Math.abs(A[piv][c])) piv = r;
    if (piv !== c) {
      [A[c], A[piv]] = [ A[piv], A[c] ];
      [b[c], b[piv]] = [ b[piv], b[c] ];
    }
    const d = A[c][c] || 1e-14;
    for (let r = 0; r < n; r++) {
      if (r === c) continue;
      const f = A[r][c] / d;
      if (!f) continue;
      for (let k = c; k < n; k++) A[r][k] -= f * A[c][k];
      b[r] -= f * b[c];
    }
  }
  return A.map((row, i) => b[i] / (row[i] || 1e-14));
}

/**
 * Map model to fast-path code for isoQ/isoPsi: DSL=0, SSL=1, LINEAR=2, else 3.
 *
 * Inputs:
 *   model : string - MODELS key
 * Outputs:
 *   kind : number - 0 | 1 | 2 | 3
 */
function isoKind(model) {
  return model === "DSL" ? 0 : model === "SSL" ? 1 : model === "LINEAR" ? 2 : 3;
}

/**
 * Precompute T-dependent isotherm coefficients once for the closed-form fast paths.
 * Other models return {model,T,params} so evaluation falls back to MODELS.
 *
 * Inputs:
 *   comp : object - {model, params} with optional params._basis
 *   T    : number - Temperature [K]
 * Outputs:
 *   coeffs : object - {b,d,qb,qd} | {b,qs} | {H} | {model,T,params}
 */
function isoCoeffs(comp, T) {
  const model = comp.model, p = comp.params, bs = p._basis || "bar";
  if (model === "DSL") return {
    b: affBar(p.b0, p.dHb, bs, T, 1),
    d: affBar(p.d0, p.dHd, bs, T, 1),
    qb: p.qsb,
    qd: p.qsd
  };
  if (model === "SSL") return {
    b: affBar(p.b0, p.dH, bs, T, 1),
    qs: p.qs
  };
  if (model === "LINEAR") return {
    H: affBar(p.b0, p.dH, bs, T, 1)
  };
  return {
    model,
    T,
    params: p
  };
}

/**
 * Pure-component loading q(P) using the fast-path coefficients; clamped to >= 0, NaN->0.
 *
 * Inputs:
 *   k : number - Kind code from isoKind
 *   c : object - Coefficients from isoCoeffs
 *   P : number - Pressure [bar-basis units]
 * Outputs:
 *   q : number - Loading [mol/kg]
 */
function isoQ(k, c, P) {
  if (k === 0) {
    const bp = c.b * P, dp = c.d * P;
    const v = c.qb * bp / (1 + bp) + c.qd * dp / (1 + dp);
    return v > 0 ? v : 0;
  }
  if (k === 1) {
    const bp = c.b * P;
    const v = c.qs * bp / (1 + bp);
    return v > 0 ? v : 0;
  }
  if (k === 2) {
    const v = c.H * P;
    return v > 0 ? v : 0;
  }
  const v = MODELS[c.model].q(P, c.T, c.params);
  return isFinite(v) ? v > 0 ? v : 0 : 0;
}

/**
 * Reduced spreading pressure psi(P)=int q dlnP; closed form for DSL/SSL/LINEAR.
 * Other models call MODELS[model].psi; non-finite results return 0.
 *
 * Inputs:
 *   k : number - Kind code from isoKind
 *   c : object - Coefficients from isoCoeffs
 *   P : number - Pressure [bar-basis units]
 * Outputs:
 *   psi : number - Reduced spreading pressure [mol/kg]
 */
function isoPsi(k, c, P) {
  if (k === 0) return c.qb * Math.log(1 + c.b * P) + c.qd * Math.log(1 + c.d * P);
  if (k === 1) return c.qs * Math.log(1 + c.b * P);
  if (k === 2) return c.H * P;
  const v = MODELS[c.model].psi(P, c.T, c.params);
  return isFinite(v) ? v : 0;
}

/**
 * Binary IAST: Newton in w_i=ln P*_i on psi_1=psi_0 and sum x_i=1 (25 fixed iterations).
 * Uses dpsi/dlnP = q; step damped to max |dw| of 2. Ideal-mixing total loading.
 *
 * Inputs:
 *   comps  : object[] [2] - {model, params} per component
 *   y      : number[] [2] - Gas mole fractions
 *   Ptotal : number - Total pressure [bar-basis units]
 *   T      : number - Temperature [K]
 * Outputs:
 *   result : object - {x[2], Pstar[2], qT, qAds[2]} adsorbed fractions, loadings
 */
function iast2Solve(comps, y, Ptotal, T) {
  const k0 = isoKind(comps[0].model), c0 = isoCoeffs(comps[0], T);
  const k1 = isoKind(comps[1].model), c1 = isoCoeffs(comps[1], T);
  const y0 = y[0], y1 = y[1];
  const qP0 = isoQ(k0, c0, Ptotal), qP1 = isoQ(k1, c1, Ptotal);
  const qS = qP0 + qP1 || 1e-12;
  let w0 = Math.log(Math.max(y0 * Ptotal / (qP0 / qS), 1e-10));
  let w1 = Math.log(Math.max(y1 * Ptotal / (qP1 / qS), 1e-10));
  for (let it = 0; it < 25; it++) {
    const Ps0 = Math.exp(w0), Ps1 = Math.exp(w1);
    const ps0 = isoPsi(k0, c0, Ps0), ps1 = isoPsi(k1, c1, Ps1);
    const qs0 = isoQ(k0, c0, Ps0), qs1 = isoQ(k1, c1, Ps1);
    const x0 = y0 * Ptotal * Math.exp(-w0), x1 = y1 * Ptotal * Math.exp(-w1);
    const F0 = ps1 - ps0, F1 = x0 + x1 - 1;
    const det = -qs0 * -x1 - qs1 * -x0 || 1e-14;
    const b0 = -F0, b1 = -F1;
    const dw0 = (b0 * -x1 - b1 * qs1) / det;
    const dw1 = (-qs0 * b1 - -x0 * b0) / det;
    const ad0 = dw0 < 0 ? -dw0 : dw0, ad1 = dw1 < 0 ? -dw1 : dw1;
    const ms = Math.max(ad0, ad1, 1e-12);
    // Newton step damped so no |dw| exceeds 2 (factor-e^2 change in P*).
    const dm = ms > 2 ? 2 / ms : 1;
    w0 += dm * dw0;
    w1 += dm * dw1;
  }
  const Ps0 = Math.exp(w0), Ps1 = Math.exp(w1);
  const x0 = y0 * Ptotal * Math.exp(-w0), x1 = y1 * Ptotal * Math.exp(-w1);
  const qF0 = isoQ(k0, c0, Ps0), qF1 = isoQ(k1, c1, Ps1);
  const qTi = x0 / Math.max(qF0, 1e-12) + x1 / Math.max(qF1, 1e-12);
  const qT = qTi > 0 ? 1 / qTi : 0;
  return {
    x: [ x0, x1 ],
    Pstar: [ Ps0, Ps1 ],
    qT,
    qAds: [ x0 * qT, x1 * qT ]
  };
}

/**
 * Extended (competitive) Langmuir for SSL/DSL pairs: shared b- and d-site denominators.
 * Throws for any other model; loadings clamped to >= 1e-8.
 *
 * Inputs:
 *   comps  : object[] [2] - {model, params} per component (SSL or DSL)
 *   y      : number[] [2] - Gas mole fractions
 *   Ptotal : number - Total pressure [bar-basis units]
 *   T      : number - Temperature [K]
 * Outputs:
 *   result : object - {x[2], Pstar[2]=partial P, qT, qAds[2]} in IAST shape
 */
function competitiveSolve(comps, y, Ptotal, T) {
  const siteParams = (model, p) => {
    const bs = p._basis || "bar";
    if (model === "SSL") {
      const b = affBar(p.b0, p.dH, bs, T, 1);
      return [ p.qs, b, 0, 0 ];
    }
    if (model === "DSL") {
      const b = affBar(p.b0, p.dHb, bs, T, 1);
      const d = affBar(p.d0, p.dHd, bs, T, 1);
      return [ p.qsb, b, p.qsd, d ];
    }
    throw new Error(`Competitive isotherm mode only supports SSL/DSL, got '${model}'`);
  };
  const [qsb0, b0, qsd0, d0] = siteParams(comps[0].model, comps[0].params);
  const [qsb1, b1, qsd1, d1] = siteParams(comps[1].model, comps[1].params);
  const P0 = y[0] * Ptotal, P1 = y[1] * Ptotal;
  const denomB = 1 + b0 * P0 + b1 * P1;
  const denomD = 1 + d0 * P0 + d1 * P1;
  const clampQ = v => isFinite(v) && v > 0 ? v : 1e-8;
  const qAds0 = clampQ(qsb0 * b0 * P0 / denomB + qsd0 * d0 * P0 / denomD);
  const qAds1 = clampQ(qsb1 * b1 * P1 / denomB + qsd1 * d1 * P1 / denomD);
  return {
    x: [ qAds0 > 0 ? 1 : 0, qAds1 > 0 ? 1 : 0 ],
    Pstar: [ P0, P1 ],
    qT: qAds0 + qAds1,
    qAds: [ qAds0, qAds1 ]
  };
}

/**
 * IAST entry point: single-present-component and zero-capacity (inert) short-circuits,
 * binary fast path via iast2Solve, else general n-component damped Newton.
 *
 * Inputs:
 *   comps  : object[] [n] - {model, params} per component
 *   y      : number[] [n] - Gas mole fractions
 *   Ptotal : number - Total pressure [bar-basis units]
 *   T      : number - Temperature [K]
 * Outputs:
 *   result : object - {x[n], Pstar[n], qT, qAds[n]} mixture equilibrium
 */
function iastSolve(comps, y, Ptotal, T) {
  const n = comps.length;
  const qAt = (i, P) => {
    const v = MODELS[comps[i].model].q(P, T, comps[i].params);
    return isFinite(v) ? Math.max(v, 0) : 0;
  };
  const Y_MIN = 1e-12;
  const present = [];
  for (let i = 0; i < n; i++) if (y[i] > Y_MIN) present.push(i);
  if (present.length <= 1) {
    const k = present.length ? present[0] : 0;
    const q = qAt(k, Ptotal);
    return {
      x: y.map((_, i) => i === k ? 1 : 0),
      Pstar: y.map((_, i) => i === k ? Ptotal : 0),
      qT: q,
      qAds: y.map((_, i) => i === k ? q : 0)
    };
  }
  if (n === 2) {
    const capOf = (model, p) => {
      if (model === "DSL") return (p.qsb || 0) + (p.qsd || 0);
      if (model === "TYPEV") return (p.qs || 0) + (p.qsH || 0);
      if (model === "QUAD") return 2 * (p.qs || 0);
      if ([ "SSL", "TOTH", "ANTILANG", "SSLF", "BET", "SIPSH" ].includes(model)) return p.qs || 0;
      return null;
    };
    const CAP_ZERO = 1e-9;
    const cap0 = capOf(comps[0].model, comps[0].params);
    const cap1 = capOf(comps[1].model, comps[1].params);
    // Zero-capacity component (inert gas) bypasses IAST: other gas is single-component.
    const inert0 = cap0 !== null && cap0 < CAP_ZERO;
    const inert1 = cap1 !== null && cap1 < CAP_ZERO;
    if (inert0 || inert1) {
      const kReal = inert0 ? 1 : 0;
      const qReal = qAt(kReal, y[kReal] * Ptotal);
      return {
        x: y.map((_, i) => i === kReal ? 1 : 0),
        Pstar: y.map((_, i) => i === kReal ? y[kReal] * Ptotal : 0),
        qT: qReal,
        qAds: y.map((_, i) => i === kReal ? qReal : 0)
      };
    }
    return iast2Solve(comps, y, Ptotal, T);
  }
  const psiAt = (i, P) => {
    const v = MODELS[comps[i].model].psi(P, T, comps[i].params);
    return isFinite(v) ? v : 0;
  };
  const qP = comps.map((_, i) => qAt(i, Ptotal));
  const qS = qP.reduce((a, b) => a + b, 0) || 1e-12;
  let w = qP.map((q, i) => Math.log(Math.max(y[i] * Ptotal / (q / qS), 1e-10)));
  for (let it = 0; it < 25; it++) {
    const Ps = w.map(Math.exp), psi = comps.map((_, i) => psiAt(i, Ps[i])), qs = comps.map((_, i) => qAt(i, Ps[i]));
    const x = w.map((wi, i) => y[i] * Ptotal * Math.exp(-wi));
    const F = new Array(n);
    for (let i = 0; i < n - 1; i++) F[i] = psi[i + 1] - psi[0];
    F[n - 1] = x.reduce((a, b) => a + b, 0) - 1;
    const J = Array.from({
      length: n
    }, () => new Array(n).fill(0));
    for (let i = 0; i < n - 1; i++) {
      J[i][0] = -qs[0];
      J[i][i + 1] = qs[i + 1];
    }
    for (let j = 0; j < n; j++) J[n - 1][j] = -x[j];
    const dw = solveLinear2x2(J, F.map(v => -v));
    const ms = Math.max(...dw.map(Math.abs), 1e-12);
    const dm = ms > 2 ? 2 / ms : 1;
    for (let i = 0; i < n; i++) w[i] += dm * dw[i];
  }
  const Ps = w.map(Math.exp), x = w.map((wi, i) => y[i] * Ptotal * Math.exp(-wi));
  const qF = comps.map((_, i) => qAt(i, Ps[i]));
  const qTi = x.reduce((s, xi, i) => s + xi / Math.max(qF[i], 1e-12), 0);
  const qT = qTi > 0 ? 1 / qTi : 0;
  return {
    x,
    Pstar: Ps,
    qT,
    qAds: x.map(xi => xi * qT)
  };
}
