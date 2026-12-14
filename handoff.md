# Handoff — CSAR Simulator (מערכת חילוץ נוטשים)

Single-file mockup of a combat search-and-rescue (CSAR) decision-support tool. Hebrew, RTL UI.
App code lives in `index.html` (~550 lines: CSS, HTML, one `<script>`). No build step, no backend, **no internet needed**.

| File | What |
|---|---|
| `index.html` | the whole app |
| `vendor/leaflet.min.js`, `vendor/leaflet.min.css` | Leaflet 1.9.4, vendored |
| `vendor/three.min.js`, `vendor/OrbitControls.js` | three.js r128 (last non-module build, works from `file://`), vendored |
| `terrain.js` | heightmap (600×415) + downscaled map texture as data URIs, for the 3D view. Made by `make_map.py` (WebGL can't read `map.jpg` over `file://`) |
| `map.jpg` | fictional terrain map (4000×2766), shown with `L.imageOverlay`: coastal plain, central ridge, mountain massifs (`MASSIFS` in `make_map.py`) and meandering canyons (seeded random walks) |
| `make_map.py` | regenerates `map.jpg` (numpy + Pillow, fixed seed). Reads `LAT0..LON1`, `PAD_LAT/PAD_LON` and `TOWNS` from `index.html`, so rerun it after changing those |

## Run

Open `index.html` in a browser (works from `file://`, offline). Max zoom is 11 because the map is a single image.
Click anywhere on the map to simulate a pilot ejection.

## Operator flow

1. **New scenario** (`תרחיש חדש`): random SAM sites, enemy ground forces and fighter patrols over a fictional border.
2. **Click the map**: a pilot ejects there. Enemy search parties spawn near the pilot (enemy territory only).
3. **Nothing flies yet.** The `בחירת מסוק חילוץ` card (top-left of map) opens with a dropdown of all helicopters,
   sorted by projected success rate; #1 is tagged `המלצת מערכת`. Changing the dropdown previews that helo's
   route in orange and shows its info (type, base/alert, success %, ETA, flight time, threat exposure, approach, air cover).
4. **`אשר ושגר`** launches the chosen helo plus the nearest fighter (RESCAP). Until takeoff the operator can switch helos;
   the alert clock restarts at the moment of selection.
5. Sim runs: fighter reaches pilot → search zone shrinks → helo flies in from the suggested side → pickup → RTB.
6. Full report (`דוח ראשוני`) does **not** auto-open; open it from the status pill at the bottom of the map.

## Features & where they live

| Feature | Key code |
|---|---|
| World ↔ lat/lng (1000×600 px world, 1 px = 0.3 km) | `toLL`, `fromLL`, `S` |
| Threat field (SAMs weighted `SAM_W`, ground units by type `w`) | `threatAt`, `buildGrid`, `expo`, `inThreatLen` |
| Threat-avoiding routing (A* on 10 px grid + string-pulling) | `astar`, `smooth` |
| RESCAP fighter sweeps the search zone in a lawnmower pattern (rounded turns, re-planned each pass as the zone shrinks) | `sweep`; consts `SWEEP_SPD/SWEEP_TURN/SWEEP_GAP` |
| Jagged search polygon, shrinks onto pilot after RESCAP arrives | `newZone`, `zonePts`, `zoneR`; consts `ZONE_R/ZONE_MIN/ZONE_N` |
| Approach-side suggestion (16 bearings, 15 km final leg scored by threat; only the winning arrow is drawn) | `approach`; consts `APPR/APPR_N` |
| Road network: `TOWNS` are anchor points only (not drawn); `make_map.py` connects them with roads baked into `map.jpg` | `TOWNS` |
| Enemy ground forces (10 random + 2–4 "hunters" per ejection) | `GROUND_TYPES`, `newScenario`, `eject` |
| Diversion-fire suggestions (A-1, A-2; away from approach, pulling hunters away, off the helo route) | `diversion`, `segDist` |
| Helo options ranked by success % | `success`, plans built in `eject` |
| Operator approval / switching | `selectPlan`, `renderPick` (card), `mission.phase` (`await → scramble → enroute → pickup → rtb → done`; with the car: `enroute → ugvOut → pickup → ugvBack → rtb`) |
| Rescue method per mission (`#pickMode`): direct, or unmanned car (UGV). Helo lands at an LZ on the approach leg (≥3 km out, first point not covered by enemy ground forces), car drives LZ→pilot→LZ. Switchable until takeoff; each method has its own ranked plans | `plansFor`, `plansBy`, `setMode`, `arm`, `carPos`, `onLz`; consts `UGV_D/UGV_SPD` |
| Report dialog | `renderReport` |
| **Training mode** (`מצב תרגול`): random ejection in enemy land; info cards flow into `#feed` by sim time / sim events (explosion coords → possible-pilot polygon → aircraft in the air with fuel → RESCAP question → weather → SAM picture → what the RESCAP sees (reveals hunters) → beacon + radio (pilot injured or not) → pilot located → approach question → helo + method in the pick card → fire-support and SEAD questions). Hidden until reported: pilot, zone, search parties, routes, diversion points; pick card hides success % and the recommendation; the report and the log don't leak answers. Debrief (score, per-decision explanation and decision time) opens in the report dialog when the mission ends | `setupTrain` (step list), `trainTick`, `card`, `ask`, `gradePlan`, `debrief`, `sv` (visibility gate), `m.seen`, `m.fGo` (RESCAP launched before the helo); const `RESCAP_MIN` |
| Collapsible side panel (`☰ שכבות` in the top bar) | `body.noside` |
| Side panel: collapsible sections + operator log | `renderLayers`, `log`, `collapsed`, `logs` |
| Simulation tick / drawing | `update`, `draw` (canvas overlay re-projected every frame) |
| 3D view (rail button `3D`): terrain mesh, SAM domes, routes as terrain-following tubes, helo flying NOE, RESCAP, follow-cam; click terrain = ejection | `init3d`, `build3d` (rebuilt when scenario/mission/layers change), `draw3d`, `hAt`; consts `VZ` (vertical exaggeration), `ALT`, `F_ALT` |

## Known shortcuts

- **Training answers come from the same toy models**: the "correct" helo/method/approach is whatever `success()`/`approach()` rank highest; the RESCAP answer is the nearest jet with fuel for transit + `RESCAP_MIN`. (search `shortcut:` in the file)

- **Linear lat/lng projection**, fine for the current ~1.6° theatre only.
- **UGV scoring is a toy too**: car exposure weighted 0.3 (no crew), ground time counts only enemy ground forces, car drives a straight line (ignores terrain/canyons).
- **`success()` is a toy model**: weighted threat-minutes + time-to-pilot. Ranks sensibly; not real probabilities.
  Swap in real Pk / doctrine data here.

## Not done / natural next steps

- Fighter (RESCAP) is still auto-picked (nearest); could get the same dropdown as helos.
- Hunters and diversion fire are static: hunters don't actually move toward the fire.
- Approach scoring ignores terrain masking (hills/valleys).
- Helo flies to the exact pilot position from the start; doesn't wait for the search zone to close.
- Operator log is in-memory only (lost on refresh); excludes zoom/pan and system events (takeoff, pickup).
- Log section sits at the bottom of the side panel; may want it on top.

## Testing

- Built-in self-checks run on load (`console.assert`, end of script): route endpoints, projection round-trip,
  pilot always inside search zone, approach picks min score, diversion in enemy land and off-route, success monotonic.
- Headless smoke test used during development: copy `index.html`, inject a `<script>` before `</body>` that calls
  `eject({x:620,y:300})`, drives `#pickSel` / `#pickGo`, and writes results to `document.title`; then run
  `msedge --headless=new --user-data-dir=<tmp> --virtual-time-budget=8000 --dump-dom <file>` (or `--screenshot`).
- Syntax check: extract the `<script>` block and run `node --check`.
