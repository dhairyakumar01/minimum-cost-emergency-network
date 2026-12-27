# Minimum-Cost Emergency Communication Network Using MST

A graph-theory and urban-infrastructure engineering project that models emergency-service facilities across Bengaluru (BBMP region) using custom **Prim's** and **Kruskal's** Minimum Spanning Tree (MST) algorithms, independent mathematical verification, an interactive Flask web platform with REST API, a Streamlit exploratory dashboard, and a Flutter client.

> **Live deployment (Vercel):** `https://minimum-cost-emergency-network.vercel.app`

---

## Table of Contents

1. [Problem Statement & Motivation](#problem-statement--motivation)
2. [Important Conceptual Distinction](#important-conceptual-distinction)
3. [Features](#features)
4. [Technology Stack](#technology-stack)
5. [Architecture & Repository Structure](#architecture--repository-structure)
6. [Dataset & Provenance](#dataset--provenance)
7. [Algorithms & Mathematical Methodology](#algorithms--mathematical-methodology)
8. [Empirical Benchmarks](#empirical-benchmarks)
9. [Installation & Local Execution](#installation--local-execution)
10. [API Reference](#api-reference)
11. [Testing](#testing)
12. [Known Limitations](#known-limitations)
13. [Future Improvements](#future-improvements)
14. [Attribution & License Notes](#attribution--license-notes)

---

## Problem Statement & Motivation

Given **1,255** emergency facility locations in Bengaluru (hospitals/clinics, police stations, and fire stations), how can we interconnect every facility into a single communication backbone with the **minimum possible total edge weight**, and verify—independently of the algorithm that built the tree—that the solution is both structurally valid and mathematically optimal?

This project applies Discrete Mathematics and Graph Theory (DMGT) concepts to a real OpenStreetMap-derived dataset, pairing:
- **Custom implementations** of Prim's algorithm (binary min-heap) and Kruskal's algorithm (Disjoint Set Union with union-by-rank and path compression/halving).
- **Independent validation** via graph-property checks (`src/validation.py`) and an $O(V \log V)$-preprocessed Lowest Common Ancestor (LCA) binary-lifting cycle-property oracle (`backend/services/graph_engine.py`).
- **Interactive exploration** via a Flask SPA + REST API (including road-network dispatch ranking via OSRM) and a standalone Streamlit analytical dashboard.

---

## Important Conceptual Distinction

> **An MST minimizes total network edge weight. It does NOT solve shortest-path routing, fastest ambulance dispatch, or real-world emergency resource allocation.**

| Concept | What This Project Computes | Does It Guarantee... |
| --- | --- | --- |
| **Global MST (`K_1255`)** | Minimum total straight-line Haversine span across all 1,255 facilities (1,254 edges, `480.1784 km`) | Minimum total weight spanning all vertices — **not** redundancy (single-edge failure disconnects the tree) or shortest pairwise paths |
| **Incident Scenario Road MST/MSF** | Local road-network spanning tree/forest using OSRM travel time (`S_T`), road distance (`S_D`), or exact integer compromise weights | Minimum total road-graph backbone — **not** fastest emergency dispatch |
| **Direct Dispatch Ranking** | Ranked directly by OSRM point-to-point road duration (`facility -> incident`), independent of MST hops | Estimated car-profile routing from public/local OSRM — **not** live traffic, siren priority, or ambulance availability |
| **Fuel / Operating Cost** | Illustrative per-km project assumptions multiplied by road distance | Modeling estimates only — **not** audited government fleet costs |

---

## Features

- **Deterministic Global MST Engine (`src/`):** Computes Haversine distances, builds complete candidate graph $K_{1255}$ (`786,885` edges), executes custom Prim & Kruskal, validates both outputs, and exports CSV/JSON reports.
- **Flask Web Application & REST API (`backend/`, `frontend/`):**
  - **Dashboard:** Summary KPIs and facility breakdown.
  - **Facilities Map:** Interactive Leaflet map with clustering, agency filters, and search across 1,255 records.
  - **MST Network & Construction Simulator:** Step-by-step playback for both **Kruskal's** and **Prim's** algorithms across the global graph or a local 5 km incident-radius graph.
  - **Emergency Simulation:** Incident location selection, OSRM road-matrix retrieval (backed by precomputed SQLite route cache), independent direct dispatch ranking, road-network MST/MSF construction, compromise trade-off sweep ($k \in [0..10]$), and LCA cycle-property verification.
  - **Results & Statistics:** Real saved benchmark and validation outputs from `results/`.
- **Streamlit Dashboard (`app.py`):** Four-screen analytical app reading CSV/JSON outputs (`Dashboard`, `Facilities Map`, `MST Network`, `Comparison & Validation`).
- **Flutter Client (`flutter_app/`, compiled web build in `public/app/`):** Cross-platform mobile/web client consuming the production Flask API.
- **Reproducible Experiments (`benchmark.py`, `src/experiments.py`):** Multi-trial scalability benchmarks across $N$ and controlled non-tree edge-density sparsification ($\rho$).

---

## Technology Stack

- **Core Algorithms & Data:** Python 3.11+, NumPy, Pandas
- **Backend Web API:** Flask 3.x, flask-cors, SQLite (WAL mode; `/tmp` tmpfs on Vercel serverless with gzipped cache decompression)
- **Web Frontend:** Vanilla JavaScript, HTML5, CSS3, Leaflet
- **Exploratory Dashboard:** Streamlit, Folium, `streamlit-folium`, Plotly
- **Mobile / Web Client:** Flutter / Dart (`flutter_app/`)
- **Testing:** pytest (135 deterministic/integration tests across 11 modules)
- **Deployment:** Vercel Python WSGI (`api/index.py`, `vercel.json`) with Edge CDN static routing

---

## Architecture & Repository Structure

```text
minimum_cost_emergency_network/
├── api/
│   └── index.py                  # Vercel WSGI entrypoint + PATH_INFO rewrite middleware
├── backend/
│   ├── config.py                 # Paths, port, and canonical agency alias mapping
│   ├── flask_app.py              # Flask app factory, pre-warming, error handlers, static serving
│   ├── routes/
│   │   ├── health.py             # GET /api/health
│   │   ├── facilities.py         # GET /api/facilities, /api/facilities/<id>
│   │   ├── network.py            # GET /api/mst/full, /api/mst/trace, /api/mst/compare
│   │   └── scenarios_bp.py       # Dispatch scenarios, audit, geocode, benchmarks, manifest
│   └── services/
│       ├── data_service.py       # Cached CSV loader, dataset SHA-256 provenance, MST loader
│       ├── audit_service.py      # Cached dataset audit & <=5 m proximity duplicate check
│       ├── graph_engine.py       # Integer-weighted Prim, Kruskal, DSU, LCA oracle, compromise sweep
│       ├── routing_service.py    # OSRM client, RAM cache, SQLite WAL persistence (.db.gz bootstrap)
│       ├── scenario_service.py   # 9-stage dispatch & road-MST pipeline with cache provenance
│       └── simulator_service.py  # Step-by-step global & 5 km incident algorithm traces
├── src/
│   ├── mst_network.py            # Canonical Haversine, CSV loader, Prim, Kruskal (float km)
│   ├── validation.py             # Independent 8-check MST validator
│   ├── simulation.py             # Standalone incident simulation across static MST
│   ├── local_mst_comparison.py   # Local incident-radius Prim vs Kruskal comparison
│   ├── transportation_cost.py    # Diesel-derived illustrative vehicle cost model & OSRM helper
│   ├── geocoding.py              # Landmark registry + rate-limited Nominatim client
│   ├── experiments.py            # Scalability (N) and controlled density (rho) experiments
│   └── data_quality.py           # Exploratory proximity and completeness audit script
├── data/
│   ├── processed/
│   │   └── emergency_facilities.csv   # 1,255 OSM-derived BBMP emergency facilities
│   ├── cache/routes.db.gz             # Compressed precomputed OSRM route cache (426k pairs)
│   └── scenarios.db.gz                # Compressed scenario result cache
├── data_sources/
│   └── source_register.csv       # Raw GeoJSON provenance and SHA-256 register
├── frontend/ & public/           # Web SPA assets (public/app/ contains compiled Flutter web)
├── flutter_app/                  # Flutter/Dart mobile & web client source
├── results/                      # Saved MST CSVs, validation_report.json, benchmark.json, scalability_results.json
├── tests/                        # Automated pytest suite
├── app.py                        # Four-screen Streamlit dashboard
├── run_analysis.py               # Rebuilds complete graph, Prim/Kruskal MSTs, and validation report
├── benchmark.py                  # Repeated 10-run Prim vs Kruskal benchmark -> results/benchmark.json
├── requirements.txt              # Core + Flask runtime dependencies (used by Vercel)
├── requirements-streamlit.txt    # Extends requirements.txt with Streamlit & streamlit-folium
├── requirements-dev.txt          # Extends requirements.txt with pytest
└── vercel.json                   # Edge caching headers and API/static rewrite rules
```

> **Note on two parallel implementations:** `src/mst_network.py` uses floating-point kilometres for the academic CLI/Streamlit workflow, while `backend/services/graph_engine.py` uses exact integer units (millimetres, deciseconds, decimetres) with deterministic `(weight, min(u,v), max(u,v))` tie-breaking for the Flask API and LCA cycle-property oracle.

---

## Dataset & Provenance

- **File:** `data/processed/emergency_facilities.csv` (SHA-256: `293930b3db46e55910f68494a3c7bd6652a9af0ff7fa06a761f94d9bec78d943`)
- **Source:** OpenStreetMap-derived GeoJSON exports (registered in `data_sources/source_register.csv`).
- **Record Count:** **1,255** facilities (0 invalid coordinates, 1,255 unique IDs)
  - Hospitals / Clinics: **1,097**
  - Police Stations: **138**
  - Fire Stations: **20**
- **Geographic Extent:** Latitude `12.850065` to `13.149884`, Longitude `77.449857` to `77.749495` (1 record, `way/1050574678` Kumbalagodu Police Station at lon `77.4498569`, sits just outside the provisional `77.45` boundary).
- **Known Data-Quality Observations** (verified by `reports/data_quality_summary.json` and `audit_service.py`; **no records were silently deleted**):
  - 24 facilities have missing names.
  - 2 records share exact coordinates (`way/1544830710` SPS Surgicals and unnamed `way/1544831540` at `12.9541576, 77.6608368`), yielding a valid `0.0000 km` MST edge.
  - 13 facility pairs lie within 5 m (5 share the same name and agency).
  - `data/processed/historical_incidents.csv` contains headers only (no incident rows).

---

## Algorithms & Mathematical Methodology

### 1. Geographic Distance — Haversine Formula
Both `src/mst_network.py` and `backend/services/graph_engine.py` compute great-circle distance on a sphere of mean Earth radius **$R = 6371.0088\text{ km}$**:

$$a = \sin^2\left(\frac{\Delta\phi}{2}\right) + \cos(\phi_1)\cos(\phi_2)\sin^2\left(\frac{\Delta\lambda}{2}\right), \qquad d = 2R\arcsin\left(\sqrt{\min(1, \max(0, a))}\right)$$

All Haversine functions validate that coordinates are finite numbers within $\phi \in [-90, 90]$ and $\lambda \in [-180, 180]$, raising `ValueError` instead of allowing Python's `min(1, NaN)` / `max(0, NaN)` behavior to silently return `20,015.11 km` or `0.0 km`.

### 2. Graph Construction
- **Global Model:** Complete undirected graph $K_{1255}$ with $\binom{1255}{2} = 786{,}885$ candidate edges weighted by Haversine km.
- **Incident Scenario Model:** Undirected road graph formed only for pairs where **both** directed OSRM measurements (`u -> v` and `v -> u`) succeed. Symmetric round-trip weights are $S_T(u,v) = t_{uv} + t_{vu}$ (deciseconds) and $S_D(u,v) = d_{uv} + d_{vu}$ (decimetres). In dense urban clusters exceeding 40 eligible facilities, the pipeline ranks by Haversine distance and builds the real-time routing graph from the top 40 closest facilities + incident origin.

### 3. Weight Models (Clarification on Previous 70/15/15 Concept)
The active codebase does **not** use a hardcoded `70% time / 15% cost / 15% distance` formula. Instead:
- **Global MST:** Pure Haversine straight-line distance (km / integer mm).
- **Road Scenario Modes:**
  - `time`: $\min \sum S_T(e)$
  - `distance`: $\min \sum S_D(e)$
  - `compromise`: Exact integer cross-multiplied objective for $k \in \{0,\dots,10\}$:
    $$N_e(k) = k \cdot S_T(e) \cdot D^* + (10 - k) \cdot S_D(e) \cdot T^*$$
    where $T^*$ and $D^*$ are the optimal pure-time and pure-distance MST totals. Cross-multiplying by $D^*$ and $T^*$ eliminates unit mismatch and floating-point rounding drift.
- **Cost Assumptions (disclosed discrepancy):**
  - Flask API (`backend/services/scenario_service.py`, `ASSUMED_FUEL_RATES`): ₹12.50/km (hospital), ₹6.25/km (police), ₹18.00/km (fire).
  - Streamlit helper (`src/transportation_cost.py`, `VEHICLE_RATES`): ₹12.50/km (hospital), ₹10.00/km (police), ₹42.00/km (fire), derived from a ₹88.94/L diesel benchmark + illustrative fuel efficiency and maintenance provisions.
  - Neither set represents verified audited government fleet expenditure.

### 4. Prim's & Kruskal's Algorithms + DSU + Complexity

| Component | Complexity | Implementation Details |
| --- | --- | --- |
| Complete Graph Generation | $O(V^2)$ time & space | `itertools.combinations` over $1{,}255$ facilities = `786,885` edges |
| **Prim's Algorithm** | $O((V + E)\log V)$ time, $O(V + E)$ space | Binary min-heap (`heapq`) with lazy deletion & deterministic tie-breaking |
| **Kruskal's Algorithm** | $O(E \log E)$ time, $O(V + E)$ space | Stable sort (`mergesort` in pandas / Timsort in Python) + DSU |
| **Disjoint Set Union (DSU)** | Amortized $O(\alpha(V))$ per op | Union by rank + path halving (`src/mst_network.py`) / full iterative path compression (`backend/services/graph_engine.py`) |
| **LCA Binary-Lifting Oracle** | $O(V \log V)$ build, $O(\log V)$ per chord query | Verifies MST cycle property: every non-tree chord key $\ge$ max tree-path edge key |

Both algorithms produce **1,254 MST edges** totaling **`480.178398 km`** (`|Prim - Kruskal| = 5.68e-14 km`, passing all 8 independent checks in `results/validation_report.json`).

---

## Empirical Benchmarks

Measured outputs saved in the repository (served dynamically by `GET /api/benchmarks` — no hardcoded curves):

### Global $K_{1255}$ (`results/benchmark.json`, 10 runs, warm-up excluded, Python 3.14.7, macOS arm64)
- **Kruskal median:** `1.5811 s` (min `1.5609`, mean `1.5834`, stdev `0.0168`)
- **Prim median:** `5.0293 s` (min `4.9383`, mean `5.0494`, stdev `0.0770`)
- **Note:** Single-machine timings on a specific Python implementation (`pandas` + pure-Python `heapq`); not a universal claim that Kruskal always beats Prim on dense graphs.

### Scalability Across $N$ (`results/scalability_results.json`, 3 trials, seed 42, Python 3.11.3, Windows)
| Vertices ($N$) | Candidate Edges | Prim Median (s) | Kruskal Median (s) | MST Weight (km) |
| ---: | ---: | ---: | ---: | ---: |
| 50 | 1,225 | 0.0279 | 0.0130 | 101.3980 |
| 100 | 4,950 | 0.1136 | 0.0521 | 161.8822 |
| 200 | 19,900 | 0.4952 | 0.1185 | 215.0282 |
| 400 | 79,800 | 2.0719 | 0.4047 | 287.4613 |
| 600 | 179,700 | 4.4140 | 0.9736 | 342.5679 |
| 800 | 319,600 | 8.1832 | 1.6763 | 392.2863 |
| 1,000 | 499,500 | 13.4359 | 4.4828 | 436.1646 |
| 1,255 | 786,885 | 20.8562 | 6.6333 | 480.1784 |

### Caching Optimization Measured During Engineering Audit
- `audit_facilities_dataset()` (previously executed uncached on every scenario and `/api/geocode` call):
  - Cold call (full $O(N^2)$ proximity scan over 786,885 pairs): **`2,150.3 ms` – `4,958.3 ms`**
  - Cached call (keyed by file `mtime_ns` + `size`): **`0.29 ms`**

---

## Installation & Local Execution

### 1. Clone and create virtual environment
```bash
git clone https://github.com/dhairyakumar01/minimum-cost-emergency-network.git
cd minimum-cost-emergency-network
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS / Linux:
source .venv/bin/activate
```

### 2. Install dependencies
```bash
# Core + Flask API & web platform:
python -m pip install -r requirements.txt

# Optional — for running the pytest suite:
python -m pip install -r requirements-dev.txt

# Optional — for running the Streamlit dashboard (app.py):
python -m pip install -r requirements-streamlit.txt
```

### 3. Run the core MST analysis CLI
```bash
python run_analysis.py
```
Outputs `results/complete_graph_edges.csv`, `results/prim_mst_edges.csv`, `results/kruskal_mst_edges.csv`, and `results/validation_report.json`.

### 4. Run the Flask Web Platform & API
```bash
python -m backend.flask_app
```
Open `http://127.0.0.1:5000`. (Or use `run_server.bat` on Windows / `run_server.sh` on macOS/Linux.)

### 5. Run the Streamlit Dashboard
```bash
python -m streamlit run app.py
```

### 6. Re-run Benchmarks & Data Quality Checks
```bash
python benchmark.py
python -m src.data_quality
```

### Environment Variables (Optional)
| Variable | Purpose | Default |
| --- | --- | --- |
| `HOST` / `PORT` | Flask bind address and port | `127.0.0.1` / `5000` |
| `OSRM_BASE_URL` | Local OSRM server URL | `http://localhost:5001` (falls back to `https://router.project-osrm.org`) |
| `SCENARIO_ADMIN_TOKEN` | Required header (`X-Admin-Token` or `Authorization: Bearer ...`) for `POST /api/scenarios/cache/clear` | Unset locally; disabled (`403`) on Vercel serverless without token |

---

## API Reference

| Method & Endpoint | Description |
| --- | --- |
| `GET /api/health` | Health status, version, facility count, `skipped_invalid_rows`, agency breakdown |
| `GET /api/facilities` | Query facilities (`?agency=`, `?search=`, `?page=`, `?per_page=`) |
| `GET /api/facilities/<id>` | Single facility lookup |
| `GET /api/mst/full` | Precomputed global MST (`?algo=kruskal|prim`) |
| `GET /api/global-mst` | Canonical alias for `/api/mst/full` |
| `GET /api/mst/trace` | Step-by-step trace (`?graph=global|incident&algo=kruskal|prim&lat=&lon=&radius_km=`) |
| `GET /api/mst/compare` | Side-by-side Prim vs Kruskal parity telemetry |
| `GET /api/dataset/audit` | Cached dataset audit (SHA-256, agency counts, <=5 m proximity pairs) |
| `GET /api/geocode?q=...` | Landmark & facility coordinate lookup |
| `POST /api/scenarios` | Run dispatch & road-MST scenario (validates finite coords, radius `0.5–30`, integer `k_param`) |
| `GET /api/scenarios` | List recent scenarios |
| `GET /api/scenarios/<id>/status` | Scenario pipeline status & stage |
| `GET /api/scenarios/<id>` | Full scenario result payload |
| `GET /api/scenarios/<id>/dispatch` | Independent direct dispatch ranking |
| `GET /api/scenarios/<id>/network` | Road-network MST/MSF edges & validation |
| `GET /api/scenarios/<id>/tradeoff` | Multi-objective compromise trade-off curve |
| `GET /api/scenarios/<id>/trace` | Scenario algorithm traces (truncated preview) |
| `GET /api/scenarios/<id>/export?format=csv|json` | Export dispatch ranking |
| `POST /api/scenarios/cache/clear` | Purge scenario cache (token-protected; `403` on Vercel without token) |
| `GET /api/benchmarks` | Real saved benchmark & scalability JSON artifacts |
| `GET /api/mst/analysis-data` | Combined benchmark, validation report, and MST CSVs |
| `GET /api/methodology/manifest` | Parameters, dataset SHA-256, weight units, and cost-model disclosure |

---

## Testing

```bash
python -m pytest tests/ -q
```

Test modules include:
- `test_mst.py` — Haversine properties, brute-force oracle checks, Boruvka cross-validation, equal weights, duplicate coords, disconnected graphs.
- `test_adversarial_suite.py` — Empty, singleton, missing-route, corrupted-tree, duplicate-ID, and invalid-compromise edge cases.
- `test_phase1_6_audit.py` — Dataset invariants, global MST parity, `0.0000 km` duplicate-coord edge, LCA binary lifting vs BFS oracle, cost-normalization equivalence.
- `test_flask_backend.py` — REST endpoints, filters, pagination, error codes, static asset serving.
- `test_scenario_pipeline.py` — Full scenario pipeline, corrupted-tree rejection, algorithm selection modes.
- `test_simulator.py` — Global & incident trace parity and API endpoints.
- `test_simulation.py` & `test_local_comparison.py` — Static MST simulation, geocoding, immutability, local Prim vs Kruskal comparison.
- `test_transportation_cost.py` — Cost modes, round-trip, sensitivity bounds, negative distance validation.
- `test_experiments.py` — Reproducibility of scalability and controlled density experiments.
- `test_engineering_excellence.py` — Regression tests for `NaN`/`Inf` Haversine rejection, zero-weight local comparison validity, audit caching, SHA-256 cache provenance, symmetric stretch ratio, compromise oracle optimality, real `/api/benchmarks` provenance, input validation, and admin token guard.

---

## Screenshots

Real captures from the Streamlit exploratory dashboard (stored in `screenshots/`):

| Dashboard Overview | Emergency Facilities Map |
| :---: | :---: |
| ![Dashboard](screenshots/06_dashboard_top.png) | ![Facilities Map](screenshots/01_facility_map_no_mst.png) |

| Prim's MST Network | Kruskal's MST Network |
| :---: | :---: |
| ![Prim MST](screenshots/02_prim_map.png) | ![Kruskal MST](screenshots/03_kruskal_map.png) |

| Algorithm Comparison | Validation Checks |
| :---: | :---: |
| ![Comparison](screenshots/04_comparison_panel.png) | ![Validation](screenshots/05_validation_checks_expanded.png) |

---

## Known Limitations

1. **No fault tolerance / redundancy:** An MST is minimally connected; a single edge failure partitions the network.
2. **Not a routing/dispatch solver:** An MST minimizes total network span, not pairwise shortest paths or emergency response time.
3. **Dense urban cap on live routing:** Scenarios with >40 facilities inside the requested radius cap the OSRM routing graph to the 40 closest facilities by Haversine distance (`DISTANCE_RANK_CUTOFF`).
4. **No live traffic / real-time availability:** OSRM uses static OSM car-profile estimates; ambulance/bed/crew availability is not modeled.
5. **Two cost-rate tables:** `backend/services/scenario_service.py` and `src/transportation_cost.py` carry different illustrative per-km assumptions (preserved for backward compatibility and explicitly disclosed in `/api/methodology/manifest`).
6. **Public OSRM & Nominatim rate limits:** Uncached online calls depend on external availability; precomputed caches (`routes.db.gz`, `scenarios.db.gz`) mitigate cold serverless failures.
7. **Serverless ephemeral storage:** On Vercel, SQLite databases reside in `/tmp` and reset on cold starts.
8. **CORS & Auth:** API sets `Access-Control-Allow-Origin: *` for public academic demo access; only the destructive cache-clear endpoint enforces token auth.
9. **Unused legacy dependencies:** `networkx` and `flask-cors` are listed in `requirements.txt` for historical compatibility but are not imported anywhere in the active codebase (all MST algorithms are custom implementations; CORS headers are set directly in `backend/flask_app.py`).
10. **Duplicate frontend folders:** `frontend/` and `public/` mirror static web assets (keep them synced when modifying UI files).

---

## Future Improvements

- Unify `src/transportation_cost.py` and `backend/services/scenario_service.py` around a single documented cost-assumption config (with explicit versioning).
- Add $k$-edge-connected / backup-link resilience analysis on top of the MST backbone.
- Migrate `routes.db` / `scenarios.db` from `/tmp` SQLite to persistent managed storage (e.g., PostgreSQL/PostGIS) for multi-user deployments.
- Add CI workflow (GitHub Actions) running `pytest` on every push.
- Extract a single shared Python package for `haversine_km`, `normalize_agency`, and graph primitives imported by both `src/` and `backend/`.
- Automate `frontend/` -> `public/` asset syncing via a build script.

---

## Attribution & License Notes

- **Facility Data:** Derived from [OpenStreetMap](https://www.openstreetmap.org/) exports (`© OpenStreetMap contributors`, subject to the **Open Database License (ODbL)**). Review ODbL attribution and share-alike obligations before redistributing derived datasets.
- **Road Routing & Geocoding:** [OSRM](https://project-osrm.org/) and [Nominatim](https://nominatim.openstreetmap.org/).
- **Diesel Benchmark Reference:** Government of Karnataka Finance Department Notification (June 15, 2024; ₹88.94/L Bengaluru retail diesel benchmark cited in `docs/transportation_cost_methodology.md`).
