"""Regression and correctness tests added during the Engineering Excellence audit.

Covers:
- NaN / Inf / out-of-range coordinate rejection across all Haversine entry points
- Analytical known-distance Haversine agreement across modules
- Zero-weight duplicate-coordinate MST validity in local_mst_comparison
- audit_facilities_dataset() caching correctness & speedup
- DataService.dataset_sha256 availability and health skipped_invalid_rows reporting
- extract_tree_paths_and_stretch() symmetric round-trip stretch ratio == 1.0
- Compromise MST validation against exact compromise objective weights
- Real benchmark loading in GET /api/benchmarks (no hardcoded fake curve)
- Input validation hardening on POST /api/scenarios (NaN, Inf, bad radius, bad k_param)
- Admin token protection on POST /api/scenarios/cache/clear
"""
import json
import math
import time
from pathlib import Path

import pandas as pd
import pytest

from src.mst_network import haversine_km as src_haversine_km, EARTH_KM
from src.transportation_cost import haversine_km as tc_haversine_km
from src.local_mst_comparison import build_local_comparison_graph, run_local_mst_comparison
from backend.services.graph_engine import (
    haversine_km as ge_haversine_km,
    kruskal_mst,
    LCABinaryLiftingOracle,
    compute_compromise_tradeoff_sweep,
)
from backend.services.audit_service import haversine_meters, audit_facilities_dataset
from backend.services.data_service import DataService
from backend.flask_app import create_app
from backend.services.scenario_service import (
    extract_tree_paths_and_stretch,
    compute_scenario_cache_key,
)


@pytest.fixture
def client():
    app = create_app()
    app.config["TESTING"] = True
    with app.test_client() as test_client:
        yield test_client


# ---------------------------------------------------------------------------
# 1. Haversine validation & cross-module consistency
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("bad_args", [
    (float("nan"), 77.5, 12.9, 77.6),
    (12.9, float("nan"), 12.9, 77.6),
    (float("inf"), 77.5, 12.9, 77.6),
    (12.9, float("-inf"), 12.9, 77.6),
    (91.0, 77.5, 12.9, 77.6),
    (-90.1, 77.5, 12.9, 77.6),
    (12.9, 181.0, 12.9, 77.6),
    (12.9, -180.5, 12.9, 77.6),
])
def test_haversine_rejects_invalid_coordinates_all_modules(bad_args):
    with pytest.raises(ValueError):
        src_haversine_km(*bad_args)
    with pytest.raises(ValueError):
        tc_haversine_km(*bad_args)
    with pytest.raises(ValueError):
        ge_haversine_km(*bad_args)
    with pytest.raises(ValueError):
        haversine_meters(*bad_args)


def test_haversine_analytical_and_cross_module_agreement():
    pairs = [
        (0.0, 0.0, 0.0, 0.0, 0.0),
        (0.0, 0.0, 1.0, 0.0, (math.pi / 180.0) * EARTH_KM),
        (0.0, 0.0, 0.0, 180.0, math.pi * EARTH_KM),
        (12.9781, 77.5696, -12.9781, 77.5696 - 180.0, math.pi * EARTH_KM),
    ]
    for lat1, lon1, lat2, lon2, expected_km in pairs:
        s = src_haversine_km(lat1, lon1, lat2, lon2)
        t = tc_haversine_km(lat1, lon1, lat2, lon2)
        g = ge_haversine_km(lat1, lon1, lat2, lon2)
        m = haversine_meters(lat1, lon1, lat2, lon2)
        assert s == pytest.approx(expected_km, abs=1e-9)
        assert t == pytest.approx(expected_km, abs=1e-9)
        assert g == pytest.approx(expected_km, abs=1e-9)
        assert m == pytest.approx(expected_km * 1000.0, abs=1e-6)


# ---------------------------------------------------------------------------
# 2. Local comparison zero-weight duplicate coordinate MST validity
# ---------------------------------------------------------------------------

def test_local_comparison_accepts_zero_weight_mst():
    facs = pd.DataFrame([
        {"facility_id": "H1", "facility_name": "Hosp A", "facility_type": "hospital", "latitude": 12.9781, "longitude": 77.5696},
        {"facility_id": "P1", "facility_name": "Police A", "facility_type": "police_station", "latitude": 12.9781, "longitude": 77.5696},
        {"facility_id": "F1", "facility_name": "Fire A", "facility_type": "fire_station", "latitude": 12.9781, "longitude": 77.5696},
    ])
    local_nodes, candidate_edges, _ = build_local_comparison_graph(12.9781, 77.5696, facs, radius_km=1.0)
    res = run_local_mst_comparison(local_nodes, candidate_edges)
    assert res["prim"]["total_weight_km"] == pytest.approx(0.0, abs=1e-12)
    assert res["kruskal"]["total_weight_km"] == pytest.approx(0.0, abs=1e-12)
    assert res["prim"]["is_valid"] is True
    assert res["kruskal"]["is_valid"] is True


# ---------------------------------------------------------------------------
# 3. Audit service caching & DataService SHA-256 provenance
# ---------------------------------------------------------------------------

def test_audit_facilities_dataset_is_cached_and_consistent():
    first = audit_facilities_dataset(force_refresh=True)
    t0 = time.perf_counter()
    second = audit_facilities_dataset()
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    assert first["sha256"] == second["sha256"]
    assert first["valid_records_count"] == 1255
    assert first["invalid_records_count"] == 0
    assert elapsed_ms < 100.0, f"Expected cached audit call < 100 ms, got {elapsed_ms:.2f} ms"


def test_data_service_exposes_real_sha256_and_invalid_count():
    ds = DataService()
    sha = ds.dataset_sha256
    assert sha is not None and len(sha) == 64
    key1 = compute_scenario_cache_key(12.9781, 77.5696, "fire", 5.0, "time", 5)
    key2 = compute_scenario_cache_key(12.9781, 77.5696, "fire", 5.0, "time", 5, dataset_sha256=sha)
    assert key1 == key2
    health = ds.get_health_status()
    assert health["skipped_invalid_rows"] == 0


# ---------------------------------------------------------------------------
# 4. Stretch ratio unit consistency & compromise MST optimality oracle
# ---------------------------------------------------------------------------

def test_stretch_ratio_compares_roundtrip_to_roundtrip():
    vertices = ["incident_0", "F1", "F2"]
    # Direct edge incident_0 <-> F1 has fwd=100 ds, rev=120 ds -> s_t_ds=220 ds
    tree_edges = [
        {"u": "incident_0", "v": "F1", "s_t_ds": 220},
        {"u": "F1", "v": "F2", "s_t_ds": 100},
    ]
    directed = {
        ("F1", "incident_0"): {"duration_ds": 100, "distance_dm": 1000},
        ("incident_0", "F1"): {"duration_ds": 120, "distance_dm": 1050},
        ("F2", "incident_0"): {"duration_ds": 150, "distance_dm": 1400},
        ("incident_0", "F2"): {"duration_ds": 150, "distance_dm": 1400},
    }
    res = extract_tree_paths_and_stretch("incident_0", vertices, tree_edges, directed)
    by_id = {r["facility_id"]: r for r in res["node_telemetry"]}
    # Direct 1-hop edge must have exact stretch_ratio == 1.0 (not 2.2!)
    assert by_id["F1"]["stretch_ratio"] == 1.0
    assert by_id["F1"]["direct_roundtrip_time_ds"] == 220
    # 2-hop edge: cum_w = 320, direct roundtrip = 300 -> 1.067
    assert by_id["F2"]["stretch_ratio"] == pytest.approx(320 / 300, abs=1e-3)


def test_compromise_mst_passes_cycle_property_under_compromise_weights():
    vertices = ["incident_0", "A", "B", "C"]
    # Conflicting time vs distance trade-off
    edges = [
        {"u": "incident_0", "v": "A", "duration_ds": 100, "distance_dm": 5000, "weight": 100},
        {"u": "incident_0", "v": "B", "duration_ds": 300, "distance_dm": 1000, "weight": 300},
        {"u": "incident_0", "v": "C", "duration_ds": 200, "distance_dm": 2000, "weight": 200},
        {"u": "A", "v": "B", "duration_ds": 150, "distance_dm": 4000, "weight": 150},
        {"u": "B", "v": "C", "duration_ds": 120, "distance_dm": 1200, "weight": 120},
        {"u": "A", "v": "C", "duration_ds": 400, "distance_dm": 1500, "weight": 400},
    ]
    sweep = compute_compromise_tradeoff_sweep(vertices, edges)
    assert sweep["status"] == "COMPUTED"
    t_star = sweep["t_star_ds"]
    d_star = sweep["d_star_dm"]
    pt = sweep["tradeoff_points"][5]  # k = 5
    eval_edges = [
        dict(e, compromise_weight=5 * int(e["duration_ds"]) * d_star + 5 * int(e["distance_dm"]) * t_star)
        for e in edges
    ]
    oracle = LCABinaryLiftingOracle(vertices, pt["edges"], weight_key="compromise_weight")
    cert = oracle.verify_cycle_property(eval_edges, pt["edges"])
    assert cert["is_optimal"] is True
    assert cert["violations_count"] == 0


# ---------------------------------------------------------------------------
# 5. API integrity, real benchmarks, input validation, and auth guard
# ---------------------------------------------------------------------------

def test_api_benchmarks_matches_saved_artifacts(client):
    resp = client.get("/api/benchmarks")
    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["success"] is True

    scal_path = Path("results/scalability_results.json")
    bench_path = Path("results/benchmark.json")
    scal = json.loads(scal_path.read_text(encoding="utf-8"))
    bench = json.loads(bench_path.read_text(encoding="utf-8"))

    data = payload["data"]
    assert data["benchmarks"]["kruskal_median_runtime_sec"] == bench["kruskal_seconds"]["median"]
    assert data["benchmarks"]["prim_median_runtime_sec"] == bench["prim_seconds"]["median"]
    assert len(data["scalability_curve"]) == len(scal["summary"])
    assert data["scalability_curve"][0]["nodes"] == scal["summary"][0]["vertices"]
    assert data["scalability_curve"][0]["kruskal_ms"] == round(scal["summary"][0]["kruskal_median_s"] * 1000.0, 2)


@pytest.mark.parametrize("bad_payload", [
    {"incident_lat": "NaN", "incident_lon": 77.5696},
    {"incident_lat": 12.9781, "incident_lon": "inf"},
    {"incident_lat": 12.9781, "incident_lon": 77.5696, "radius_km": "NaN"},
    {"incident_lat": 12.9781, "incident_lon": 77.5696, "radius_km": None},
    {"incident_lat": 12.9781, "incident_lon": 77.5696, "k_param": "abc"},
])
def test_api_scenarios_rejects_malformed_inputs_with_400(client, bad_payload):
    resp = client.post("/api/scenarios", json=bad_payload)
    assert resp.status_code == 400
    assert resp.get_json()["success"] is False


def test_api_cache_clear_requires_token_when_configured(client, monkeypatch):
    monkeypatch.setenv("SCENARIO_ADMIN_TOKEN", "test-secret-token")
    unauth = client.post("/api/scenarios/cache/clear")
    assert unauth.status_code == 401
    wrong = client.post("/api/scenarios/cache/clear", headers={"X-Admin-Token": "wrong"})
    assert wrong.status_code == 401


def test_api_cache_clear_disabled_on_serverless_without_token(client, monkeypatch):
    monkeypatch.delenv("SCENARIO_ADMIN_TOKEN", raising=False)
    monkeypatch.setenv("VERCEL", "1")
    resp = client.post("/api/scenarios/cache/clear")
    assert resp.status_code == 403


def test_haversine_accepts_numpy_real_scalars_and_rejects_bool():
    import numpy as np
    d_f32 = src_haversine_km(np.float32(12.9781), np.float32(77.5696), np.float32(12.9781), np.float32(77.5696))
    d_i64 = ge_haversine_km(np.int64(0), np.int64(0), np.int64(1), np.int64(0))
    assert d_f32 == pytest.approx(0.0, abs=1e-12)
    assert d_i64 == pytest.approx((math.pi / 180.0) * EARTH_KM, abs=1e-9)
    with pytest.raises(ValueError):
        src_haversine_km(True, 0.0, 1.0, 0.0)
    with pytest.raises(ValueError):
        ge_haversine_km(False, 0.0, 1.0, 0.0)


@pytest.mark.parametrize("non_dict", [[1, 2, 3], "hello", 42])
def test_api_scenarios_rejects_non_object_json_with_400(client, non_dict):
    resp = client.post("/api/scenarios", json=non_dict)
    assert resp.status_code == 400
    assert resp.get_json()["success"] is False


def test_src_and_backend_mst_engines_agree_on_real_subset():
    from src.mst_network import load_facilities, build_complete_edges, prim_mst as sp, kruskal_mst as sk
    from backend.services.graph_engine import prim_mst as gp, kruskal_mst as gk

    df = load_facilities("data/processed/emergency_facilities.csv").head(40)
    edges_df = build_complete_edges(df)
    p_df, p_w = sp(df, edges_df)
    k_df, k_w = sk(df, edges_df)

    verts = df["facility_id"].tolist()
    ge_edges = [{"u": r.u, "v": r.v, "weight": int(round(r.weight_km * 1_000_000))} for r in edges_df.itertuples(index=False)]
    gp_res = gp(verts, ge_edges)
    gk_res = gk(verts, ge_edges)

    assert len(p_df) == len(k_df) == gp_res["edge_count"] == gk_res["edge_count"] == 39
    assert p_w == pytest.approx(k_w, abs=1e-9)
    assert gp_res["total_integer_weight"] == gk_res["total_integer_weight"]
    assert gp_res["total_integer_weight"] / 1_000_000.0 == pytest.approx(p_w, abs=1e-4)

    def edge_set_df(edf):
        return {(min(r.u, r.v), max(r.u, r.v)) for r in edf.itertuples(index=False)}

    def edge_set_list(el):
        return {(min(e["u"], e["v"]), max(e["u"], e["v"])) for e in el}

    assert edge_set_df(p_df) == edge_set_df(k_df) == edge_set_list(gp_res["mst_edges"]) == edge_set_list(gk_res["mst_edges"])
