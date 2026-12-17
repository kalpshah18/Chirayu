"""Weibull accelerated-failure-time fit on ORNL Titan GPU lifetimes (PLAN §4.1, task C2).

Same data and covariates as the Cox model in ``titan_condition_pricing.py``
(cage dummies, node slot, manufacturing batch; failure = ``dead``, i.e.
off-the-bus or double-bit error). Outputs:

- kappa: the Weibull shape (lifelines ``rho_``) with its 95% CI; this is the
  shape of the GSU survival curve S(g) = exp(-(g/eta)^kappa).
- af_by_cage: time-acceleration factor of each cage vs the coolest cage,
  AF = exp(-beta_cage) (a hot-cage card ages AF times faster), with 95% CI.
- implied_ea: the activation energy that would make an Arrhenius GSU clock
  reproduce AF for an assumed cage temperature gap dT in {5, 10, 15} C,
  Ea = ln(AF) k_B / (1/T_cool - 1/T_hot), with T_cool = the GSU reference
  temperature (an assumption, labelled). Compared with the configured Ea band.

Writes ``artifacts/calibration/titan_aft.json``. ``titan_condition_pricing.py``
is unchanged; its ``results.json`` stays the golden reference for the shortlist.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from lifelines import WeibullAFTFitter

from tools.artifacts import ROOT, param, write_artifact

DATA = ROOT / "data" / "public" / "titan" / "gc_summary_loc.csv"
DT_GRID = [5.0, 10.0, 15.0]


def load() -> pd.DataFrame:
    d = pd.read_csv(DATA)
    d["E"] = d["dead"].astype(int)
    return d


def design(d: pd.DataFrame) -> pd.DataFrame:
    x = pd.get_dummies(d[["cage", "node", "batch"]].astype(str), drop_first=True).astype(float)
    x["years"] = d["years"].clip(lower=1e-3)  # Weibull needs strictly positive durations
    x["E"] = d["E"]
    return x


def implied_ea(af: float, dt: float, t_cool_c: float, k_b: float) -> float:
    t_cool = t_cool_c + 273.15
    t_hot = t_cool + dt
    return float(np.log(af) * k_b / (1.0 / t_cool - 1.0 / t_hot))


def main() -> dict:
    d = load()
    x = design(d)
    aft = WeibullAFTFitter()
    aft.fit(x, duration_col="years", event_col="E")
    s = aft.summary

    rho = s.loc[("rho_", "Intercept")]
    kappa = {"est": float(np.exp(rho["coef"])), "lo": float(np.exp(rho["coef lower 95%"])),
             "hi": float(np.exp(rho["coef upper 95%"]))}

    af = {}
    for cage in ("cage_1", "cage_2"):
        row = s.loc[("lambda_", cage)]
        # lambda_ scales time: T = exp(beta'x) * W, so a positive beta means longer life.
        af[cage] = {"est": float(np.exp(-row["coef"])), "lo": float(np.exp(-row["coef upper 95%"])),
                    "hi": float(np.exp(-row["coef lower 95%"]))}

    k_b = param("wear_params", "time_at_temperature_power.boltzmann_ev_per_k")
    t_cool_c = param("wear_params", "reference.T_ref_c")
    ea_hot = load_band("hot_regime")
    ea_cool = load_band("cool_regime")
    band = [min(ea_cool[0], ea_hot[0]), max(ea_cool[1], ea_hot[1])]
    table = []
    for dt in DT_GRID:
        e = implied_ea(af["cage_2"]["est"], dt, t_cool_c, k_b)
        lo = implied_ea(af["cage_2"]["lo"], dt, t_cool_c, k_b)
        hi = implied_ea(af["cage_2"]["hi"], dt, t_cool_c, k_b)
        e_mid = implied_ea(af["cage_1"]["est"], dt / 2, t_cool_c, k_b)
        before = load_band("hot_regime", "range_before_titan")
        table.append({"dT": dt, "ea": e, "ea_lo": lo, "ea_hi": hi, "ea_middle_cage_at_half_dT": e_mid,
                      "inside_configured_band": bool(band[0] <= e <= band[1]),
                      "inside_band_before_titan": bool(min(band[0], before[0]) <= e <= before[1])})

    out = {
        "data": {"n_gpus": int(len(d)), "failures": int(d["E"].sum()), "gpu_years": float(d["years"].sum()),
                 "covariates": "cage dummies (vs cage 0, the coolest), node slot, batch",
                 "source": "ORNL Titan GPU lifetimes (Ostrouchov et al. SC20), data/public/titan/gc_summary_loc.csv"},
        "kappa": kappa,
        "af_by_cage": af,
        "implied_ea": table,
        "implied_ea_assumptions": {"t_cool_c": t_cool_c, "t_cool_source": "GSU reference temperature (assumption)",
                                   "dT_grid_c": DT_GRID, "dT_source": "assumed cage temperature gap (PLAN §4.1)"},
        "configured_ea_band_ev": {"cool_regime": ea_cool, "hot_regime": ea_hot, "union": band,
                                  "hot_regime_before_titan": load_band("hot_regime", "range_before_titan")},
        "fit": {"log_likelihood": float(aft.log_likelihood_), "concordance": float(aft.concordance_index_),
                "aic": float(aft.AIC_)},
    }
    write_artifact("calibration/titan_aft.json", out, seed=None, inputs=[DATA.relative_to(ROOT).as_posix()])
    print(f"kappa {kappa['est']:.3f} [{kappa['lo']:.3f}, {kappa['hi']:.3f}]; AF hot {af['cage_2']['est']:.3f} "
          f"[{af['cage_2']['lo']:.3f}, {af['cage_2']['hi']:.3f}], AF middle {af['cage_1']['est']:.3f}")
    for r in table:
        print(f"  dT={r['dT']:>4}: Ea={r['ea']:.2f} eV  inside band {band}: {r['inside_configured_band']}")
    return out


def load_band(regime: str, key: str = "range") -> list[float]:
    from tools.artifacts import load_config

    node = load_config("wear_params")["time_at_temperature_power"]["activation_energy_ev"][regime]
    return list(node.get(key, node["range"]))


if __name__ == "__main__":
    main()
