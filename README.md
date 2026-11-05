# Battery Passport PoC

ESILV x Capgemini Engineering hackathon, problematic 02. A web application that follows one faulty battery from the garage scan to the sorting centre decision, on a Neo4j graph, with four role interfaces:

| Role | Device | What it does in the app |
|---|---|---|
| Garage | Tablet | Scans the QR code, reads BMS data and the internal resistance of each module, records its own measurements, asks the client to put the battery to waste, confirms safe removal |
| Battery Passport owner (manufacturer) | Desktop | Issues QR labels (one PNG or an A4 sheet of all labels), is notified when a battery becomes Waste, sends it to a sorting centre, sees the decision |
| Sorting centre | Mobile | Confirms reception (Waste status and hash chain checked), inspects the 5 modules, gets a weighted Reuse, Remanufacture, Repurpose or Recycle recommendation, records the decision |
| Client (car owner) | Mobile | Sees health, warranty and status of their own battery, declares an accident, and answers the garage: may the battery go to waste (NEW-05)? |

Scope follows `App_System_Design_Update.pdf`: the brief's mandatory flow plus Challenge 3, with one shared security layer (login, role filtering, status rules, notifications, hash-chained event log). Challenges 1, 2, 4 and 6 are out of scope.

## Run it

Prerequisite: Docker Desktop.

```bash
cp .env.example .env          # optional, every value has a default
docker compose up --build
```

| URL | What |
|---|---|
| http://localhost:3000 | The application |
| http://localhost:8000/docs | API (OpenAPI, try the endpoints) |
| http://localhost:7474 | Neo4j Browser, user `neo4j`, password `batterypass` |

On first start the backend waits for Neo4j and loads the sample dataset (12 batteries) automatically.

### Share it publicly (Windows, one double-click)

Start Docker Desktop, then double-click **`start-public-demo.bat`**. The script:

1. builds and starts Neo4j, the API and the interface;
2. sets `ALLOW_RESET=false` and a random `JWT_SECRET` in `.env`, since the login page shows the demo accounts to everyone;
3. opens a Cloudflare Quick Tunnel (the `cloudflared` service, profile `cloudflare`, no account needed) and reads the `https://<random>.trycloudflare.com` link;
4. writes that link to `PUBLIC_BASE_URL`, restarts the API and regenerates `qr_labels.pdf` so the printed labels open the public link;
5. copies the link to the clipboard, saves it in `PUBLIC_URL.txt` and opens it.

The link works while this computer and Docker Desktop stay on, and it changes each time the tunnel restarts (run the script again, then reprint the labels). Quick Tunnels have no uptime guarantee and accept up to 200 requests at a time, enough for a demo. Stop with **`stop-public-demo.bat`**; the data stays in the `neo4j_data` volume.

### Phones and the in-app scanner

The camera only works over HTTPS (or on localhost). Use the ngrok profile:

```bash
# put NGROK_AUTHTOKEN in .env, then
docker compose --profile tunnel up --build
```

Open http://localhost:4040 to read the public `https://....ngrok-free.app` URL, set it as `PUBLIC_BASE_URL` in `.env`, run `docker compose up -d backend` and click "Generate all QR labels" again so the labels point to the tunnel. The label link never contains battery data, only `https://<host>/p/<batteryPassportId>`.

### Reset the demo

As the owner: `POST /admin/reset` from the API docs, or

```bash
docker compose exec backend python -m app.seed --reset
```

## Test accounts

Every account uses the password `demo1234`. The login page lists them and fills the form on click.

| Role | Email | Organisation | Scope |
|---|---|---|---|
| Passport owner | owner@voltara.example | Voltara Battery Systems SAS | all 12 batteries |
| Garage | garage@martin.example | Garage Martin Électrique (garage-01) | BP-0001 to BP-0003 |
| Garage | garage@rivedroite.example | Atelier Rive Droite (garage-02) | BP-0004 |
| Sorting centre | sorting@revolt.example | ReVolt Sorting Centre (sorting-01) | BP-0005 to BP-0012, plus what is sent to it |
| Sorting centre | sorting@circulo.example | Circulo Tri Nord (sorting-02) | what is sent to it |
| Client | client1@example.com | | owns BP-0001, BP-0013, BP-0014, BP-0017, BP-0019 |
| Client | client2@example.com | | owns BP-0004, BP-0015, BP-0016, BP-0018, BP-0020 |

## Demo batteries (In service)

`data/demo_batteries.csv` adds BP-0013 to BP-0020, all Original and in service at a garage. The four at garage-01 belong to client1, the four at garage-02 to client2, so each of the two client accounts owns five batteries. The file is separate from the workbook export, so `scripts/prepare_dataset.py` never overwrites it. If the battery goes through the whole flow with no module defect seen at inspection, the engine gives:

| Battery | Model | Garage | Client | SOCE | Profile | Expected outcome |
|---|---|---|---|---|---|---|
| BP-0013 | EV-75 NMC811 | garage-01 | client1 | 81% | module 2 above the limit | Remanufacture via MD-005 (S about 71) |
| BP-0014 | EV-60 LFP | garage-01 | client1 | 90% | healthy, young | Reuse via MD-003 (S about 88) |
| BP-0015 | EV-75 NMC811 | garage-02 | client2 | 73% | aged evenly | Repurpose via MD-001 (S about 56) |
| BP-0016 | LMT-0.5 NMC622 | garage-02 | client2 | 79% | e-bike pack | Reuse via MD-002 (S about 63) |
| BP-0017 | EV-75 NMC811 | garage-01 | client1 | 61% | 3 faulty modules, warranty expired | Recycle, no matching demand |
| BP-0018 | EV-60 LFP | garage-02 | client2 | 66% | many cycles, hot | Repurpose via MD-004 (S about 50) |
| BP-0019 | EV-75 NMC811 | garage-01 | client1 | 87% | accident reported (#93) | Reuse via MD-003 (S about 71); mark a module Severe at inspection and it becomes Recycle |
| BP-0020 | LMT-0.5 NMC622 | garage-02 | client2 | 64% | worn, many events | Repurpose via MD-004, S about 33, just above the threshold of 30: a Minor defect at inspection can push it to Recycle |

Garage measurements entered during the demo replace the BMS values in the score, so the numbers move with what you type.

To add them to a database that is already running, without losing its history:

```bash
docker compose up -d --build backend
docker compose exec backend python -m app.seed
```

## Demo script (about 3 minutes)

1. **Public scan.** Open http://localhost:3000/p/BP-0001 without logging in: identifier, manufacturer, model and public static data only, no status.
2. **QR issuing.** Owner, "Generate all QR labels": one A4 PDF with 12 labels; each battery gets `qrUrl` and a `QR_ISSUED` event.
3. **Role scope.** Garage Martin opens BP-0001 and sees the five modules (M3 at 155% of the limit); opening BP-0004 (at another garage) shows only public data.
4. **Client.** client1 sees health, warranty and status of BP-0001 and declares an accident: the garage is notified.
5. **Measurements.** The garage types the measured resistance of each module (for example `0.0226, 0.0235, 0.0581, 0.023, 0.022`) and saves. The BMS values stay, the history shows both sources with author and time.
6. **Client consent and status change.** The garage clicks "Ask the client". client1 gets the diagnosis and the warranty coverage and answers "Yes, it can go to waste" ("No" keeps the battery in service, see BP-0004 with client2). The status changes to Waste at once (no manufacturer approval step); garage and owner are notified.
7. **Removal and transfer.** The garage confirms safe removal (dismantling #36 and safety #39 links). The owner sends the battery to ReVolt Sorting Centre.
8. **Reception and decision.** On a phone, the sorting centre confirms reception (Waste and hash chain checked), inspects the 5 modules (M3 minor overheating marks) and gets **Remanufacture via MD-005**. Open BP-0011 and switch the weights to the safety-first profile: the recommendation turns to Recycle.
9. **Integrity.** In Neo4j Browser run `MATCH (e:Event {chainId:'BP-0002', seq:3}) SET e.data = '{}'`, then "Verify the chain" on BP-0002 (owner, Event log tab): event 3 is reported as the first broken one.

## Architecture

```
Layer 1  Next.js interfaces   public QR page, client, garage, owner, sorting centre
           |  /api/* (same-origin proxy, the browser never reaches Neo4j)
Layer 2  FastAPI backend
           shared layer   login (JWT: role + organisation), role filtering, status rules,
                          notifications, event log with hash chain
           modules        mandatory workflow | inspection and measurements | decision engine
Layer 3  Neo4j 5          organisers' dump model + team extension, QR label sheet (PDF)
```

Four rules from the design are enforced in code:

1. The interface never talks to Neo4j directly (`frontend/app/api/[...path]/route.ts` proxies to the API).
2. Modules never check permissions themselves: `app/security.py` (who), `app/access.py` (what they may see) and `app/rules.py` (whether the step is valid now) run before any business code.
3. Every change to the graph creates an `Event` in the same transaction (`app/events.py`).
4. On dump nodes only `BatteryInstance.status` (plus `qrUrl`, `qrIssuedAt`) is ever written. Garage and centre measurements are new `Measurement` nodes; owner edits of static data are `StaticRevision` nodes.

### Role filtering from the access matrix

`data/access_matrix.csv` is the "Access matrix" tab of the team workbook. It is the single configuration table: an attribute is returned when its regulation level is Public, or when the user's role has "Reading = Yes" and the battery is in the user's scope (owner: batteries it builds; garage: batteries located at it; sorting centre: batteries held or sent to it; client: batteries linked by `OWNS`). Measurements are accepted only for attributes where the role has "Editing = Yes" (garage: #53, #57, #75, #93; sorting centre: #53, #57, #63, #75). The owner's "Edit static data" lists every static attribute with Editing = Yes except #1 (the QR links depend on it) and #11 (changed only through the workflow). NEW-05 (the car owner's decision) is edited by the client only, read by the garage and checked by the sorting centre at reception. `backend/tests/test_access_matrix.py` checks every Reading and Editing cell against the API.

Note: the Excel file in `data/source/` still lists all NEW-05 rows under "Sorting center"; `data/access_matrix.csv` holds the corrected rows (Garage R V T, Car owner R V E T, Sorting center R V). Save the corrected workbook there before running `scripts/prepare_dataset.py` again, otherwise the script brings the old rows back.

### Status rules

| Current step | Action | Who | System checks |
|---|---|---|---|
| Original | Declare an accident | Client | battery linked by `OWNS` |
| Original | Record a measurement | Garage | battery at their garage |
| Original | Ask the client to put the battery to waste | Garage | at their garage, at least one garage measurement, no open request; with no client linked, the status becomes Waste directly |
| Awaiting client | Consent yes / no (NEW-05) | Client | battery linked by `OWNS`; "yes" sets the status to Waste, "no" keeps it in service (Original) |
| Waste | Confirm removal | Garage | battery at their garage |
| Waste, removed | Send to a sorting centre | Passport owner | target is a sorting centre |
| In transfer | Receive | Sorting centre named on the transfer | status Waste, Waste validated by the car owner, hash chain valid |
| Received | Inspect, measure, decide | Sorting centre holding the battery | decision needs all 5 modules inspected |

Errors: 401 not logged in, 403 wrong role or battery outside scope, 409 step not valid now, 422 invalid input.

### Decision engine (Challenge 3)

`backend/app/services/decision_engine.py`, pure functions:

1. Safety gate: any module with a Severe defect gives Recycle ("safety rule").
2. Module check: current resistance = #74 x (1 + #75); faulty above the manufacturer limit.
3. Eligibility: an open `MarketDemand` must match category, chemistry, minimum SOCE and deadline. Reuse and Repurpose need 0 faulty modules; Remanufacture needs 1 or 2 plus #36, #37, #38.
4. Score S from 8 weighted criteria, `S = 10 x sum(w x s) / sum(w)`, missing inputs dropped and weights rescaled.
5. Threshold S_min (default 30), then priority Reuse, Remanufacture, Repurpose and the most urgent matching demand.

Weights and parameters live in `DecisionCriteria` nodes, editable on the Criteria page; the API refuses weights that do not add up to 100% (422). With the default settings the engine reproduces the expected outcome of all 8 Waste batteries:

| Battery | Outcome | Demand | S |
|---|---|---|---|
| BP-0005 | Remanufacture | MD-005 | 68.6 |
| BP-0006 | Repurpose | MD-001 | 51.6 |
| BP-0007 | Recycle (safety gate) | | not scored |
| BP-0008 | Reuse | MD-003 | 88.0 |
| BP-0009 | Recycle (no matching demand) | | 25.1 |
| BP-0010 | Repurpose | MD-001 | 63.9 |
| BP-0011 | Repurpose (Recycle with safety-first weights, or without MD-004) | MD-004 | 35.4 |
| BP-0012 | Reuse | MD-002 | 60.3 |

Scores computed for 5 November 2026; the age criterion moves S by under one point per month. Set `REFERENCE_DATE` to freeze it.

### Hash chain

Each battery has its own chain (`EventChain` node, events linked by `PREVIOUS`), plus a `SYSTEM` chain for criteria and market demand changes. `h_n = SHA256(payload_n || h_(n-1))`, `h_0 = 0...0`. Events that create an append-only node (Measurement, Inspection, AccidentReport, RecyclingDecision, StaticRevision) also store that node's digest, so "Verify" detects an edited event, an edited measurement and a status changed outside the API.

## Graph model

Dump part (Figure 1 of the brief): `Company -HAS_TYPE-> Type -HAS_MODEL-> Model -HAS_BATTERY_INSTANCE-> BatteryInstance`, with `Composition` (Anode, Cathode, Electrolyte), `StaticPerformance`, `StaticDurability`, `Circularity`, `Certification`, `CarbonFootprint` on the model, `DynamicPerformance` and `DynamicDurability` on the instance, and `EconomicOperator -BUILD-> BatteryInstance`.

Extension: `Organization`, `User` (`WORKS_FOR`, `OWNS`), `Module` (`HAS_MODULE`), `Measurement` (`HAS_MEASUREMENT`, `MEASURED_BY`), `Event` (`HAS_EVENT`, `PREVIOUS`, `BY`), `AccidentReport`, `StatusChangeRequest`, `Notification` (`NOTIFIES`), `TransferOrder` (`FOR`, `FROM`, `TO`), `LOCATED_AT`, `Inspection` (`HAS_INSPECTION`), `DecisionCriteria`, `MarketDemand`, `RecyclingDecision` (`FOR`, `USED`, `MATCHES`), `StaticRevision`.

All node and property names are in `backend/app/dictionary.py`. If the organisers' real dump uses other names, change them there. The seed script matches batteries by `batteryPassportId` and creates dump nodes only when missing, so the real dump can be loaded first.

Useful Neo4j Browser queries:

```cypher
// the journey of BP-0001
MATCH p=(b:BatteryInstance {batteryPassportId:'BP-0001'})-[:HAS_EVENT]->(:Event) RETURN p;
// who holds what
MATCH (b:BatteryInstance)-[:LOCATED_AT]->(o:Organization) RETURN o.name, collect(b.batteryPassportId);
// decisions with their demand
MATCH (d:RecyclingDecision)-[:FOR]->(b), (d)-[:MATCHES]->(m:MarketDemand) RETURN b.batteryPassportId, d.option, d.score, m.useCase;
```

## Dataset

`data/source/` holds the team workbook. `scripts/prepare_dataset.py` turns its "Dataset" and "Access matrix" tabs into the CSV files the seed reads, as the design asks: UTF-8, one column per value (#74, the five #75 increases, #59 to #61, #84, #91 and #92), added columns model, location and client, one inspection row per module (NEW-01). NEW-03 weights live in `decision_criteria.csv`, NEW-02 demands in `market_demand.csv`, and NEW-04 only becomes `expected_results.csv`, the test oracle, never loaded as a decision.

```bash
pip install openpyxl
python scripts/prepare_dataset.py   # after editing the workbook
```

## Tests

The 10 acceptance scenarios of the design run end to end through the API (`backend/tests/test_acceptance.py`), plus the engine against the expected results (`test_decision_engine.py`). They use an embedded OpenCypher engine (FalkorDB Lite) so they need neither Docker nor a Neo4j server:

```bash
cd backend
pip install -r requirements-dev.txt
pytest -q
```

`python tests/dev_server.py` starts the API on the same embedded engine for interface work without Docker; the frontend then runs with `cd frontend && npm install && npm run dev` (it proxies to http://localhost:8000).

## Assumptions and limits

1. There is no manufacturer approval step: the client's yes (NEW-05) changes the status to Waste, and the owner is only notified. The slide (step 5) and the matrix row #11 ("the owner validates and changes the status") still describe the approval and should be updated. The client consent step is stored as a `ClientConsent` node linked to the `StatusChangeRequest` (the matrix suggests `RecyclingDecision`, which only exists later, at the sorting centre). A battery with no linked client goes straight to the owner.
2. The client's access to dynamic data relies on Art. 77(2) of Regulation 2023/1542; the implementing act is not adopted yet, so this is a PoC assumption.
3. Client data is minimal (GDPR): a test account and the `OWNS` link, no name, address or vehicle data.
4. After the decision the status stays Waste, although the matrix lets the sorting centre edit #11. Reuse, Repurpose or Remanufacture would need a new passport (Art. 77(7)), which belongs to Challenge 6: the decision is recorded, no new passport is created.
5. Not built on purpose: per-organisation signatures, key management, external hash anchoring, MFA, rate limiting, blockchain.
6. Demo passwords and the default `JWT_SECRET` are for the PoC only.
