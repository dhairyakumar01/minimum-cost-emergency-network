# Technical Interview Preparation Guide
**Project:** Minimum-Cost Emergency Communication Network Using MST

**Purpose:** Everything in this document is grounded directly in the actual repository files and verified test/audit results. Do **not** memorize buzzwords — read the specific files listed in [Section 11](#11-files-and-functions-you-must-personally-study) so you can trace every claim line by line.

---

## 1. 60-Second Project Introduction

> "I built a graph-theory and urban-infrastructure analysis platform for **1,255 OpenStreetMap-derived emergency facilities** in Bengaluru — 1,097 hospitals/clinics, 138 police stations, and 20 fire stations. The core engine models the city as a complete undirected graph of **786,885 Haversine-weighted edges** and runs **custom implementations of Prim's algorithm (binary min-heap) and Kruskal's algorithm (Disjoint Set Union with union-by-rank and path compression)**. Both independently converge to **1,254 edges totaling 480.1784 km**, verified by both structural tree checks and an **LCA binary-lifting cycle-property oracle**.
>
> On top of the core engine, there's a **Flask REST API + Leaflet web app** (deployed on Vercel) that also supports incident-scoped road-network graphs via OSRM with exact integer compromise weights, an **independent point-to-point dispatch ranking**, a **Streamlit exploratory dashboard**, and a **Flutter client**. During my engineering audit, I also caught and fixed real bugs — including a silent `NaN` clamping bug in Python Haversine calculations, a fabricated benchmark curve in the API, a ~2× stretch-ratio unit mismatch, a compromise-mode validation bug, and a 2.15-second uncached $O(N^2)$ audit bottleneck."

---

## 2. Architecture & Data Flow (End to End)

### Trace 1: Global MST (Static Academic Pipeline)
```text
data/processed/emergency_facilities.csv (1,255 rows)
  -> src/mst_network.py: load_facilities() [validates schema, NaN/Inf, bounds, unique IDs]
  -> src/mst_network.py: build_complete_edges() [786,885 pairs via haversine_km, R=6371.0088]
  -> src/mst_network.py: prim_mst() & kruskal_mst() [custom implementations, float km]
  -> src/validation.py: validate_mst() [8 independent checks]
  -> results/{prim,kruskal}_mst_edges.csv + validation_report.json
  -> Read by app.py (Streamlit) AND backend/services/data_service.py (Flask API)
```

### Trace 2: Incident Emergency Simulation (Flask Web Platform)
```text
User clicks map / selects preset in frontend/assets/js/app.js
  -> POST /api/scenarios (backend/routes/scenarios_bp.py)
     Validates finite lat/lon, radius_km in [0.5, 30.0], integer k_param in [0, 10]
  -> backend/services/scenario_service.py: execute_scenario_pipeline() (9 stages)
     Stage 1: Validate Bengaluru study bounds (lat 12.0–14.0, lon 77.0–78.5)
     Stage 2: Filter by agency & radius via cached audit_facilities_dataset()
              Cap dense clusters (>40) to top 40 closest facilities by Haversine
     Stage 3: routing_service.get_pairwise_measurements()
              RAM cache (loaded from data/cache/routes.db.gz -> /tmp/routes.db on Vercel)
              -> fallback OSRM table queries (both fwd and rev required; never fabricated)
     Stage 4: Construct symmetric integer edges: S_T = fwd_ds + rev_ds, S_D = fwd_dm + rev_dm
     Stage 5: Run Prim & Kruskal in backend/services/graph_engine.py
              Mode: time | distance | compromise (N_e = k*S_T*D* + (10-k)*S_D*T*)
     Stage 6: Validate structural invariants + LCABinaryLiftingOracle.verify_cycle_property()
     Stage 7: Direct dispatch ranking by (travel_time_ds, road_distance_dm, facility_id)
              — explicitly INDEPENDENT of the MST!
     Stage 8: Fetch OSRM road polylines for active tree edges
     Stage 9: Compute tree paths, symmetric stretch ratios, Kendall tau-b, trade-off curve
  -> Persisted to SQLite (WAL mode) -> Polled/displayed by frontend/assets/js/app.js
```

### Trace 3: Deployment Architecture (Vercel)
- `vercel.json` serves `/assets/*` and `/app/*` (Flutter web build) from the Edge CDN.
- `/api/*` rewrites to `api/index.py?__path__=/api/$1`, where `VercelPathMiddleware` restores `PATH_INFO` and delegates to `backend.flask_app.create_app()`.
- Because Vercel's task filesystem (`/var/task`) is read-only and background threads freeze after HTTP response return:
  - SQLite DBs are decompressed from `.db.gz` into `/tmp` (`tmpfs`).
  - `POST /api/scenarios` executes synchronously on serverless (`use_async = not is_serverless`).

---

## 3. Core Algorithms & Why Every Decision Was Made

### Why MST?
- Problem: interconnect all $V$ emergency facilities into a **single connected communication backbone** minimizing **total edge weight**.
- That is the exact textbook definition of a Minimum Spanning Tree: acyclic connected subgraph spanning all $V$ vertices with $V-1$ edges minimizing $\sum_{e \in T} w(e)$.

### Prim vs Kruskal in This Codebase
| Aspect | Prim (`src/mst_network.py` & `graph_engine.py`) | Kruskal (`src/mst_network.py` & `graph_engine.py`) |
| --- | --- | --- |
| Strategy | Grows one cut from root vertex using a min-heap | Sorts all edges globally; merges disjoint components via DSU |
| Data structure | Adjacency list + `heapq` (lazy deletion) | Sorted edge list + DSU |
| Tie-breaking | `(weight, str(c_u), str(c_v), ...)` | `(weight, str(min(u,v)), str(max(u,v)))` |
| Time complexity | $O((V + E)\log V)$ | $O(E \log E)$ |
| Disconnected graph | `src/mst_network.py` raises `ValueError`; `graph_engine.py` loops across components to return an **MSF** | `src/mst_network.py` raises `ValueError`; `graph_engine.py` returns an **MSF** |

**Why was Kruskal ~3.18× faster than Prim on $K_{1255}$ in `results/benchmark.json`?**
- Both are asymptotically $O(E \log V)$ on a dense complete graph ($E = \Theta(V^2)$), so big-O alone doesn't explain the difference.
- **Likely contributor (not micro-profiled):** Kruskal sorts edges using C-accelerated Timsort/Mergesort and exits early once $V-1 = 1{,}254$ edges are accepted (often well before scanning all 786,885 edges), whereas Prim pushes every incident edge onto a pure-Python `heapq` with lazy deletion across all 786,885 edges. Never claim Kruskal is *universally* faster on all graphs or languages — at $\rho = 0.0$ (a tree of 1,254 edges) in `results/density_results.json`, Prim median (`0.0375 s`) was actually faster than Kruskal (`0.0525 s`).

### Haversine Formula & Numerical Safety
- Uses mean Earth radius $R = 6371.0088\text{ km}$.
- Great-circle formula handles curvature accurately for city/regional distances.
- **Key bug caught & fixed:** In Python, `min(1, NaN)` evaluates `NaN < 1` (`False`) and returns **`1`**, so `2*R*asin(min(1, sqrt(NaN)))` silently returned **20,015.11 km**! Similarly `min(1.0, max(0.0, NaN))` returned **`0.0` km**! Fix: validate `math.isfinite()` and bounds `[-90, 90]` / `[-180, 180]` *before* computing trigonometry.

### DSU (Disjoint Set Union)
- `src/mst_network.py`: union by rank + **path halving** (`parent[x] = parent[parent[x]]`).
- `backend/services/graph_engine.py`: union by rank + **full iterative path compression** (avoids recursion limit on deep chains, tracks `find_ops` and `union_ops` for simulator telemetry).

### Compromise Weight Model (and the `70/15/15` Question)
- **Honest answer if asked about `70% time / 15% cost / 15% distance`:** The active codebase does **not** use 70/15/15. Why would naive weighted sums fail? Because time (seconds), distance (metres), and cost (INR) have incompatible units and ranges — changing a scale or adding a constant shifts relative importance! Also, when cost is strictly proportional to distance ($C = R_a \cdot D$ for a constant agency rate $R_a$), min-max normalized cost equals min-max normalized distance ($C_{\text{norm}} \equiv D_{\text{norm}}$), which `test_audit_h_cost_model_and_balanced_equivalence` proves explicitly.
- **What `graph_engine.py` actually does:** Exact integer cross-multiplication:
  $$N_e(k) = k \cdot S_T(e) \cdot D^* + (10 - k) \cdot S_D(e) \cdot T^*, \qquad k \in \{0, \dots, 10\}$$
  This normalizes time and distance onto dimensionless comparable scales **without floating-point rounding drift**, and measures regret $R_T = T_{\text{tree}}/T^* - 1$ and $R_D = D_{\text{tree}}/D^* - 1$.

### LCA Binary-Lifting Cycle-Property Oracle
- **Theorem (Cycle Property):** A spanning tree $T$ is an MST iff for every non-tree edge (chord) $e=(u,v)$, $w(e) \ge \max_{e' \in \text{path}_T(u,v)} w(e')$.
- Naive verification checks every chord via BFS: $O(E \cdot V) \approx 785{,}631 \times 1{,}255 \approx 10^9$ ops.
- Binary lifting (`LCABinaryLiftingOracle`) preprocesses `up[u][j]` and `max_key[u][j]` in $O(V \log V)$ and answers each chord query in $O(\log V)$ using the exact tie-breaking tuple `(weight, min(u,v), max(u,v))`.

---

## 4. Real Bugs Found & Fixed (Great Interview Stories!)

| Bug | File | Root Cause | Fix & Verification |
| --- | --- | --- | --- |
| Silent `NaN` → `20,015 km` or `0.0 km` | `src/mst_network.py`, `src/transportation_cost.py`, `backend/services/graph_engine.py`, `backend/services/audit_service.py` | Python `min(1, NaN) == 1` and `max(0, NaN) == 0` | Strict finite + WGS-84 range validation + shared delegation; parametrized tests in `test_engineering_excellence.py` |
| Hardcoded / fabricated benchmark curve | `backend/routes/scenarios_bp.py` (`/api/benchmarks`) | Static numbers didn't match `results/scalability_results.json` | Dynamically reads `results/benchmark.json` and `results/scalability_results.json` with environment provenance |
| Compromise MST falsely validated against `dist_edges` | `backend/services/scenario_service.py` | `eval_edges = time_edges if mode == "time" else dist_edges` missed `compromise` | Reconstructs exact integer `compromise_weight` edges for the LCA oracle + eliminates duplicate trade-off sweep |
| ~2× inflated `stretch_ratio` | `backend/services/scenario_service.py` | Divided symmetric round-trip tree time (`fwd + rev`) by one-way direct time (`fwd`) | Compares round-trip cumulative time against round-trip direct time (`1.000` on direct 1-hop edge) |
| 2.15 s uncached $O(N^2)$ audit on every scenario & geocode | `backend/services/audit_service.py` | Re-read CSV, SHA-256, and ran 786,885-pair loop per request | Thread-safe cache keyed by `(mtime_ns, size)` — warm latency **0.29 ms** |
| Broken cache invalidation | `backend/services/scenario_service.py` + `data_service.py` | Referenced missing `data_service.dataset_sha256`, silently falling back to `"canonical_bbmp"` | Implemented cached `DataService.dataset_sha256` property |
| Unvalidated API inputs & unauthenticated cache clear | `backend/routes/scenarios_bp.py`, `network.py` | `NaN` bypassed radius bounds; `k_param` threw 500; `/cache/clear` wiped DB without auth; 500s leaked `str(e)` | Finite/type guards returning 400; `SCENARIO_ADMIN_TOKEN` guard (`403` on Vercel without token); sanitized 500s |
| Zero-weight MST marked invalid | `src/local_mst_comparison.py` | `prim_weight > 0.0` rejected valid `0.0` MSTs on duplicate coordinates | Changed to `math.isfinite(w) and w >= 0.0` |
| SQLite `database is locked` & frozen threads on Vercel | `scenario_service.py`, `routing_service.py`, `scenarios_bp.py` | Read-only `/var/task`, schema lock contention, background threads frozen after HTTP 202 | `.db.gz` -> `/tmp`, WAL + `busy_timeout=60000` + init/write locks, synchronous serverless execution |

---

## 5. High-Probability Interview Questions & Strong Answers

### Q1. "Does an MST give the fastest route between two hospitals?"
**No.** An MST minimizes the **sum of all edge weights** to connect every vertex with $V-1$ edges. Two close facilities might be separated by many hops in the MST (high stretch ratio). For shortest path between two points, you'd run **Dijkstra / A\*** on a weighted road graph. That's why in our scenario pipeline, Stage 7 **dispatch ranking** uses direct OSRM point-to-point durations independently of the MST.

### Q2. "What happens if one link in your emergency communication MST fails?"
Because a tree is minimally connected ($|E| = |V|-1$), removing **any** edge is a bridge removal that partitions the network into exactly 2 disconnected components. To add fault tolerance, you would need a **2-edge-connected spanning subgraph** or backup redundant links (outside current scope).

### Q3. "Why is your road-graph edge symmetric (`fwd + rev`), and what if OSRM returns only one direction?"
One-way streets and traffic turns make Bengaluru road routing asymmetric (`t(u->v) != t(v->u)`). Standard Prim/Kruskal require an undirected graph. So we form an undirected edge **only if both `u -> v` and `v -> u` exist**, setting $S_T = t_{uv} + t_{vu}$ and logging asymmetry diagnostics (median, p95, max). If either direction is missing/null, the edge is **omitted**, never fabricated.

### Q4. "You have a `0.0000 km` edge in your global MST. Is that a bug?"
No — it's an authentic data feature. `way/1544830710` ("SPS Surgicals") and `way/1544831540` (unnamed) share exact coordinates `12.9541576, 77.6608368`. Because `u != v`, it is **not** a self-loop, and any valid MST must connect those two distinct facility IDs using the zero-weight edge. Our test `test_audit_b_zero_weight_edge` verifies this explicitly.

### Q5. "How do you prove your MST is actually optimal and not just *a* spanning tree?"
Two layers:
1. `src/validation.py` checks 8 structural invariants (edge count $V-1$, valid IDs, no self-loops, finite non-negative weights, no duplicates, acyclicity, single connected component, stored weights match recomputed Haversine).
2. `LCABinaryLiftingOracle` verifies the **cycle property** across every non-tree chord: `chord_key >= max_tree_key_on_path`. Zero violations guarantees optimality.

### Q6. "Why do `src/mst_network.py` and `backend/services/graph_engine.py` both implement Prim and Kruskal?"
Honest trade-off answer: The repo evolved from an academic CLI/Streamlit prototype (`src/`, pandas DataFrames, float km) into a Flask web API (`backend/`, dicts, exact integer units with simulator event traces and MSF support). Having two implementations is tech debt because bug fixes must be applied in both places — extracting a single shared core package is on my roadmap.

### Q7. "Wait — why are your fire station fuel rates ₹18/km in the API and ₹42/km in `src/transportation_cost.py`?"
Great catch — that's an **inconsistency I discovered and explicitly documented** rather than silently hiding or breaking API contracts. `scenario_service.py` kept older flat assumptions (`₹12.50 / ₹6.25 / ₹18.00`) asserted by existing API tests, while `src/transportation_cost.py` introduced diesel-derived estimates (`₹12.50 / ₹10.00 / ₹42.00` based on ₹88.94/L Bengaluru diesel). Both are illustrative estimates, not verified government audit numbers, and `/api/methodology/manifest` discloses both transparently.

### Q8. "Why did you cap dense dispatch scenarios at 40 facilities?"
Around Majestic, a 5 km radius covers **339** hospitals/clinics. A complete pairwise OSRM matrix is $340 \times 340 = 115{,}600$ pairs, which causes severe latency and public OSRM timeouts if uncached. Capping to the top 40 closest facilities by Haversine keeps live graphs fast ($41 \times 41 = 1{,}681$ pairs) while recording every dropped facility with reason code `DISTANCE_RANK_CUTOFF` and preserving `total_candidates_in_radius = 339` in the summary.

### Q9. "Is your project using a real database? What happens on Vercel?"
It uses SQLite with WAL mode and thread mutexes. On Vercel serverless, `/var/task` is read-only and ephemeral, so the app decompresses bundled `routes.db.gz` and `scenarios.db.gz` into `/tmp` (`tmpfs`) on cold start. For a multi-user production system, `/tmp` is non-persistent across instances, so I would migrate to managed Postgres/PostGIS.

### Q10. "What security issues exist right now?"
Being honest:
- `Access-Control-Allow-Origin: *` is wide open (acceptable for a read-heavy public academic demo, not for private user data).
- `POST /api/scenarios/cache/clear` is now protected by `SCENARIO_ADMIN_TOKEN` (and disabled on serverless if unset).
- OSM facility names and IDs rendered via `innerHTML` in `frontend/assets/js/app.js` are escaped with `escapeHtml()`.
- No user authentication or rate limiting on `POST /api/scenarios`.

---

## 6. Tough Follow-Ups That Expose Shallow Understanding

1. *"Walk me through exact tuple ordering in `make_edge_key` when two distinct edges have the exact same weight."*
   → `(int(weight), str(min(u, v)), str(max(u, v)))`. Because strings are compared lexicographically and endpoints are canonicalized, every simple edge has a unique strict total order — so Prim and Kruskal select the **exact same edge set**, not just the same total weight!
2. *"Why does `validate_mst` NOT prove optimality by itself?"*
   → You can build a spanning tree with a heavy chord swapped in — all 8 structural checks pass! Only the cycle-property check (`LCABinaryLiftingOracle`) or comparing against a proven MST total rejects suboptimal spanning trees. (See `test_corrupted_spanning_tree_rejection`.)
3. *"What happens to `LCABinaryLiftingOracle` if an edge has a negative weight?"*
   → It initializes `max_key` sentinel to `(-1, "", "")`. If all edge weights were `< -1`, the sentinel would falsely dominate real negative weights! It is safe only for non-negative integer weights (`>= 0`).
4. *"Why did `threading.Thread` fail on Vercel even though it worked on localhost?"*
   → Serverless runtimes freeze the container CPU immediately after sending the HTTP response. Background threads only got tiny CPU slices during subsequent polling requests, starving execution. Running synchronously on serverless gives 100% CPU until completion.
5. *"Why does `audit_facilities_dataset()` cache by `(st_mtime_ns, st_size)` instead of a plain boolean?"*
   → A boolean cache serves stale SHA-256 hashes if the CSV changes on disk. Keying by `(mtime_ns, size)` gives instant cache hits (`0.29 ms`) while automatically invalidating on file updates.

---

## 7. Files and Functions You Must Personally Study

Read these in order before any interview:

1. [`src/mst_network.py`](src/mst_network.py) — `haversine_km`, `load_facilities`, `build_complete_edges`, `prim_mst`, `kruskal_mst`.
2. [`src/validation.py`](src/validation.py) — `validate_mst` (all 8 checks).
3. [`backend/services/graph_engine.py`](backend/services/graph_engine.py) — `DisjointSetUnion`, `make_edge_key`, `kruskal_mst`, `prim_mst`, `LCABinaryLiftingOracle`, `compute_compromise_tradeoff_sweep`.
4. [`backend/services/scenario_service.py`](backend/services/scenario_service.py) — `execute_scenario_pipeline`, `extract_tree_paths_and_stretch`, `calculate_kendall_tau_b`, `compute_scenario_cache_key`.
5. [`backend/services/routing_service.py`](backend/services/routing_service.py) — `_resolve_routing_db_path`, `get_pairwise_measurements`, symmetric edge construction.
6. [`backend/services/audit_service.py`](backend/services/audit_service.py) — `audit_facilities_dataset` caching and proximity check.
7. [`backend/routes/scenarios_bp.py`](backend/routes/scenarios_bp.py) — `create_scenario`, `clear_cache_endpoint`, `get_algorithm_benchmarks`, `get_methodology_manifest`.
8. [`tests/test_engineering_excellence.py`](tests/test_engineering_excellence.py) & [`tests/test_phase1_6_audit.py`](tests/test_phase1_6_audit.py) — understand every invariant tested.

---

## 8. Suggested Practice Exercise Before Your Interview
1. On paper, trace Kruskal and Prim on a 4-vertex diamond graph with an equal-weight tie and verify how `make_edge_key` breaks the tie.
2. Open a Python shell and call `python -m pytest tests/test_engineering_excellence.py -v` and explain what each test guards against.
3. Be ready to draw the 9-stage scenario pipeline on a whiteboard in 2 minutes and point out where MST ends and direct dispatch begins.
