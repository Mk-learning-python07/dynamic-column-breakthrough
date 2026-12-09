// /api/cp_gas for the web build: NIST Shomate molar Cp of a binary mixture (bt_engine.shomate_cp, cp_gas_mixture).
import { BT } from './bt_data.js?v=e0267a439f';
import { pyFloat, pyRepr } from './bt_pyfmt.js?v=e0267a439f';
import { HttpError } from './bt_inputs.js?v=e0267a439f';

export function shomateCp(gas, T_K) {
  const [A, B, C, D, E, Tmin, Tmax] = BT.GAS_SHOMATE[gas];
  const t = Math.min(Math.max(T_K, Tmin), Tmax) / 1000.0;
  return A + B * t + C * t ** 2 + D * t ** 3 + E / t ** 2;
}

export const cpGasMixture = (y1, g1, g2, T_K) => y1 * shomateCp(g1, T_K) + (1 - y1) * shomateCp(g2, T_K);

// bt_server.validate_cp_gas
export function cpGasRequest(body) {
  const need = (k) => { if (!(body && Object.prototype.hasOwnProperty.call(body, k))) throw new HttpError(400, `Missing required field: ${pyRepr(k)}`); return body[k]; };
  const y1 = pyFloat(need('y_Feed'));
  const gas1 = need('gas1'), gas2 = need('gas2');
  const T_K = pyFloat(need('T_Feed_C')) + 273.15;
  if (!(gas1 in BT.GAS_SHOMATE) || !(gas2 in BT.GAS_SHOMATE))
    throw new HttpError(400, `No Shomate data for '${gas1}' or '${gas2}'. Available: ${Object.keys(BT.GAS_SHOMATE).join(', ')}`);
  return { Cp_gas: cpGasMixture(y1, gas1, gas2, T_K), T_K };
}
