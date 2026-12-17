"""Dashboard API and live replay (PLAN §5 B4)."""
from fastapi.testclient import TestClient

from api.main import app
from api.replay import ReplayEngine

client = TestClient(app)


def test_artifacts_served_and_paths_confined():
    assert client.get("/api/artifacts/book.json").json()["kpis"]["n"] == 500
    assert client.get("/api/artifacts/../configs/risk_params.yaml").status_code == 404


def test_price_live_matches_pricer_artifact():
    p = client.post("/api/price", json={"archetype": "steady", "term": 36, "m_bar": 0.40}).json()
    art = client.get("/api/artifacts/pricer.json").json()
    ref = next(a for a in art["per_archetype"] if a["id"] == "steady")
    assert p["source"] == "live"
    assert abs(p["B"] - ref["B"]) < 1e-6 and abs(p["flat"] - ref["flat"]) < 1e-6


def test_honest_replay_has_no_alarm_for_ten_minutes_at_60x():
    e = ReplayEngine()
    assert not any(e.tick()["alarm"] for _ in range(600))      # 600 ticks = 10 min real time at 60x


def test_k08_spoof_alarms_within_5_to_20_ticks_ten_times_out_of_ten():
    for t0 in range(0, 120, 12):
        e = ReplayEngine()
        for _ in range(t0):
            e.tick()
        e.inject("underreport_load", 0.8)
        delay = next((n for n in range(1, 30) if e.tick()["alarm"]), None)
        assert delay is not None and 5 <= delay <= 20


def test_alarm_flags_the_lease_and_reset_clears_it():
    e = ReplayEngine()
    e.inject("underreport_load", 0.8)
    alarm = next(tick for tick in (e.tick() for _ in range(20)) if tick["alarm_latched"])
    assert alarm["cusum"] > alarm["h"]
    assert e.status()["flagged"].get(e.lease_id)
    e.reset()
    assert not e.status()["flagged"] and not e.status()["alarm_latched"]
    fresh = e.tick()
    assert fresh == ReplayEngine().tick()


def test_inject_endpoint_validates_kind():
    assert client.post("/api/replay/inject", json={"kind": "nonsense", "severity": 1}).status_code == 400
    assert client.post("/api/replay/reset").json()["ok"]
