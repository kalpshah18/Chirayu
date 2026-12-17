"""Temporal first-install failure prediction in the historical Titan cohort."""
from __future__ import annotations

import hashlib

import numpy as np
import pandas as pd
from lifelines import CoxPHFitter, KaplanMeierFitter

SOURCE = "https://raw.githubusercontent.com/olcf/TitanGPULife/5b362886001192f6d03befe3ebaabb119fb2bacc/data/gc_full.csv"
SHA256 = "a1f29b9b9b67c1e8ef2370cbaf783e4eeb7ba9ccadc5511ca7056d8feeeefed8"


def experiment(path, seed, replicates):
    if hashlib.sha256(path.read_bytes()).hexdigest() != SHA256:
        raise ValueError("Titan event CSV differs from the pinned public source")
    gpu = pd.read_csv(path, dtype={"SN": str}, parse_dates=["insert", "remove"])
    # First observed installation per serial; its original location is visible at prediction time.
    gpu = gpu.sort_values("insert", kind="stable").drop_duplicates("SN").copy()
    loc = gpu.location.str.extract(r"^(c\d+-\d+)c(\d+)s(\d+)n(\d+)$")
    assert loc.notna().all(axis=None)
    gpu[["rack", "cage", "slot", "node"]] = loc.to_numpy()
    gpu["position"] = (gpu.slot.astype(int) * 4 + gpu.node.astype(int)).astype(str)
    horizon = 365
    cutoff = pd.Timestamp("2017-01-01")
    latest = pd.Timestamp("2018-07-31")
    train = gpu[gpu["insert"] < cutoff].copy()
    test = gpu[gpu["insert"].between(cutoff, latest, inclusive="left")].copy()
    train["stop"] = train["remove"].clip(upper=cutoff)
    test["stop"] = test["remove"]
    for cohort in (train, test):
        cohort["days"] = (cohort["stop"] - cohort["insert"]).dt.total_seconds().clip(lower=1) / 86400
        cohort["failure"] = (cohort["stop"] == cohort["remove"]) & cohort["event"].str.upper().isin(("OTB", "DBE"))
    y = test["failure"].to_numpy() & (test["days"].to_numpy() <= horizon)
    # IPCW Brier for the cause-specific endpoint. Censoring KM enters scoring only.
    km_censor = KaplanMeierFitter().fit(test["days"], ~test["failure"])
    G_at_failure = km_censor.predict(np.nextafter(test["days"].to_numpy(), -np.inf)).to_numpy()
    G_at_horizon = float(km_censor.predict(horizon))
    weights = np.divide(y, G_at_failure, out=np.zeros(len(test)), where=G_at_failure > 0)
    weights += (test["days"].to_numpy() > horizon) / G_at_horizon
    age = KaplanMeierFitter().fit(train["days"], train["failure"])
    errors = {"age_only": weights * (y - (1 - age.predict(horizon))) ** 2}
    for name, columns in (("age_slot", ["position"]), ("age_slot_cage", ["position", "cage"])):
        x = pd.get_dummies(train[columns], drop_first=True, dtype=float)
        z = pd.get_dummies(test[columns], drop_first=True, dtype=float).reindex(columns=x.columns, fill_value=0)
        model = CoxPHFitter(penalizer=0.001).fit(x.join(train[["days", "failure"]]), "days", "failure")
        risk = 1 - model.predict_survival_function(z, times=[horizon]).to_numpy().ravel()
        errors[name] = weights * (y - risk) ** 2
    rack, indices = np.unique(test.rack, return_inverse=True)
    rack_counts = np.bincount(indices)
    delta = np.bincount(indices, weights=errors["age_slot_cage"] - errors["age_slot"])
    sample = np.random.default_rng(seed).integers(0, len(rack), (replicates, len(rack)))
    change = delta[sample].sum(axis=1) / rack_counts[sample].sum(axis=1)
    return {"source": SOURCE, "source_sha256": SHA256, "horizon_days": horizon, "training_cutoff": str(cutoff.date()),
            "last_holdout_entry_exclusive": str(latest.date()), "development_gpus": len(train), "holdout_gpus": len(test),
            "holdout_distinct_racks": len(rack), "holdout_failures_by_horizon": int(y.sum()),
            "holdout_censored_by_horizon": int(np.sum(weights == 0)),
            "holdout_ipcw_brier": {key: float(x.mean()) for key, x in errors.items()},
            "cage_minus_no_cage_brier_95_interval": np.quantile(change, [0.025, 0.975]).tolist()}
