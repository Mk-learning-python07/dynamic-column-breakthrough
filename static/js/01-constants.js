// Shared constants (app version, gas constant, the gas table with Fuller volumes and Shomate Cp, the inert set)
// and the global error sink. Scripts load as classic globals in numeric order (bt.html); this one is first.
const APP_VERSION = "2026.09v5";

(function () {
  let reported = 0;
  const MAX = 5;
  /**
   * Global error sink: logs an unexpected error to the Logs tab and toasts once.
   * Caps at MAX=5 reports so an error loop cannot flood the UI; log/showToast are optional.
   *
   * Inputs:
   *   kind    : string - Error category, e.g. "Error" or "Unhandled promise rejection"
   *   message : string - Error message
   *   where   : string - Source location "file:line", or empty
   * Outputs:
   *   void - appends to log, shows toast; increments reported counter
   */
  function report(kind, message, where) {
    // Hard cap of MAX=5 reports so a repeating error cannot flood logs and toasts.
    if (reported >= MAX) return;
    reported++;
    const detail = `${kind}: ${message}${where ? " (" + where + ")" : ""}`;
    try {
      if (typeof log === "function") log("Unexpected error - " + detail, "err");
    } catch (e) {}
    try {
      if (typeof showToast === "function") {
        showToast(reported === MAX
          ? "An internal error occurred - see the Logs tab (further errors suppressed)"
          : "An internal error occurred - see the Logs tab", "err");
      }
    } catch (e) {}
  }
  window.addEventListener("error", e => {
    if (e.message) report("Error", e.message, e.filename ? `${e.filename.split("/").pop()}:${e.lineno}` : "");
  });
  window.addEventListener("unhandledrejection", e => {
    const r = e.reason;
    report("Unhandled promise rejection", r && r.message ? r.message : String(r), "");
  });
})();

const R_gas = 8.314463, P_std = 101325, T_std = 273.15;

// Gas constant in bar*m3 and bar*L per mol/K, for conc-basis affinity conversion.
const R_BAR_M3 = 8.314e-5, R_BAR_L = 8.314e-2;

const GASES = {
  H2: {
    mw: 2.0158811,
    dv: 7.07
  },
  N2: {
    mw: 28.0134,
    dv: 17.9
  },
  O2: {
    mw: 31.9988,
    dv: 16.6
  },
  Air: {
    mw: 28.9647,
    dv: 20.1
  },
  CO: {
    mw: 28.0101,
    dv: 18.9
  },
  CO2: {
    mw: 44.0095,
    dv: 26.9
  },
  N2O: {
    mw: 44.0128,
    dv: 35.9
  },
  H2O: {
    mw: 18.01528,
    dv: 12.7
  },
  NH3: {
    mw: 17.03052,
    dv: 14.9
  },
  CH4: {
    mw: 16.04246,
    dv: 24.42
  },
  Ar: {
    mw: 39.9481,
    dv: 16.1
  },
  Kr: {
    mw: 83.7982,
    dv: 22.8
  },
  He: {
    mw: 4.002602,
    dv: 2.88
  }
};

// Noble gases treated as non-adsorbing; gas 1 may not be one of them.
const INERT_GASES = new Set([ "He", "Ar", "Kr" ]);
