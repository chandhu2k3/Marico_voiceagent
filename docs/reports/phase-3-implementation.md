# Phase 3 Implementation and Live Voice Demo Report

- **Date:** 2026-12-09
- **Status:** Implemented and locally verified
- **Scope:** Data foundation, retailer/catalogue/inventory APIs, order workflow, live browser voice, operator console
- **Channel:** Browser audio session (Sarvam). **Not a PSTN telephone call.**
- **Workbook:** `data/raw/Marico_Synthetic_Data.xlsx` (read-only), SHA-256 `AE0C07A92988E2AE51C3E1792F7B5ED82DC6B5B965EC9FF8FAB3A63274E167B7`

---

## 1. What was delivered

### 1.1 Data foundation

A new Alembic migration adds 19 business tables:

| Area | Tables |
|---|---|
| Import provenance | `import_batches`, `import_rows` |
| Distribution | `distributors` |
| Retailers | `retailers`, `retailer_contacts`, `retailer_preferences` |
| Catalogue | `brands`, `products`, `product_packs` |
| History | `purchase_history` |
| Inventory | `inventory_snapshots`, `distributor_inventory` |
| Suppression | `suppression_entries` |
| Scenarios | `call_scenarios` |
| Live operations | `call_sessions`, `orders`, `order_items`, `callbacks`, `complaints` |

Two migrations were applied:

1. `94096d30ad3d` — Phase 3 sales data foundation.
2. `385dd621e9d1` — voice greeting text on call sessions.

All business tables carry `organization_id`. External codes are unique per organisation. Money uses `numeric`, timestamps use `timestamptz`, primary keys are application-generated UUIDs.

### 1.2 Imported workbook

The importer is `backend/scripts/import_workbook.py`. It:

- Reads the workbook read-only.
- Validates sheet names and exact headers.
- Records the file SHA-256, size and import version.
- Stages every source row in `import_rows` with a canonical SHA-256 row hash.
- Normalizes in dependency order in one transaction.
- Records a JSON reconciliation report on the batch.
- Is idempotent by `(organization_id, file_sha256, import_version)`.

Actual imported counts:

| Entity | Count |
|---|---:|
| Raw source rows | 1,439 |
| Distributors | 10 |
| Brands | 5 |
| Products | 14 |
| Sellable packs / SKUs | 20 |
| Retailers | 100 |
| Retailer contacts | 100 |
| Retailer preferences | 100 |
| Purchase-history rows | 1,000 |
| Inventory snapshots | 1 |
| Distributor-inventory lines | 200 |
| Active DNC suppressions | 3 |
| Call scenarios | 19 |

Import warnings recorded:

- Distributor names are absent from the source; no name was invented.
- Workbook README counts are stale (100 vs 200 inventory, 20 vs 19 scenarios).
- Scenario texts CS08 and CS18 end with a semicolon and look truncated.

### 1.3 APIs

Authenticated, permission-checked endpoints:

- `GET /api/v1/sales/dashboard`
- `GET /api/v1/sales/retailers`
- `GET /api/v1/sales/retailers/{id}/context`
- `GET /api/v1/sales/products`
- `GET /api/v1/sales/orders`
- `POST /api/v1/sales/orders/draft`
- `POST /api/v1/sales/orders/{id}/items`
- `DELETE /api/v1/sales/orders/{id}/items/{pack_id}`
- `POST /api/v1/sales/orders/{id}/confirm`
- `POST /api/v1/sales/retailers/{id}/callback`
- `POST /api/v1/sales/retailers/{id}/complaint`
- `POST /api/v1/sales/retailers/{id}/dnc`
- `POST /api/v1/sales/retailers/{id}/dnc/remove` (requires `suppression.remove`, reason and audit)
- `POST /api/v1/voice/sessions`
- `GET /api/v1/voice/sessions/{id}`
- `WS /api/v1/voice/sessions/{id}/stream?token=...`

New permissions: `sales.read`, `sales.write`, `orders.write`, `orders.confirm`, `voice.call`, `suppression.remove`.

### 1.4 Live voice pipeline

Implemented in `backend/app/modules/voice`:

- Sarvam client: Saaras STT, Sarvam-105B chat, Bulbul TTS.
- 16 kHz PCM16 mono browser capture over WebSocket.
- Energy VAD with pre-roll and 650 ms end-of-speech silence.
- Barge-in: browser stops queued audio and sends a control message; server cancels further TTS.
- Typed fallback that uses the same STT-skipped agent pipeline.
- Tool loop with 14 typed tools.
- Deterministic guards:
  - Explicit quantity + order verb forces `set_order_item` capture.
  - Explicit confirmation after a read-back forces `confirm_order`.
  - Inventory and history require identity verification.
  - Product/pack args are resolved against the catalogue; ambiguous results return candidates.
  - A four-digit/quantity hint never overrides a pack size.
- Per-turn latency metrics sent to the UI:
  - STT ms
  - LLM ms
  - TTS first chunk ms
  - End of speech → first audio ms

### 1.5 Operator console

`frontend/src/features/sales/live-console.tsx` provides:

- Login and organisation-scoped data.
- 100-retailer searchable list with DNC badges.
- Retailer context: language, segment, distributor, calling window, purchase history, 20 distributor stock lines.
- Live transcript with Riya / Retailer labels.
- Order panel with pack counts, unit prices, subtotal, tax-unresolved warning, confirmation evidence.
- Tool activity log.
- Live latency cards and session p50.
- Mic capture, typed input, barge-in, end-call.
- Eight scenario chips for normal ordering, price question, confirmation, complaint, callback and DNC.

All UI labels distinguish the browser voice channel from a telephone call and mark inventory as a non-live snapshot.

---

## 2. Business invariants verified

| Invariant | Evidence |
|---|---|
| Organisation comes from auth, not workbook | All API queries scope by `principal.organization_id`; importer uses the first organisation, not a row value |
| DNC blocks calls | `POST /voice/sessions` for R001 (DNC) returned HTTP 409 |
| DNC removal is separate and audited | `remove_suppression` requires `suppression.remove`, a reason, actor and before/after audit event |
| Quantity = sellable packs | `set_order_item` stores pack counts; 5-litre pack stored as quantity 1 |
| No implicit conversion | No conversion field or service; ambiguous packs return candidates |
| Stock is a dated snapshot | `inventory_snapshots.source_kind='workbook_test'`, UI shows 2026-11-20 and “not live” |
| Stock validation | Requesting more packs than the mapped distributor line returns HTTP 409/structured tool error |
| Price ownership | Order line stores the pack’s current catalogue billing price at edit time |
| Tax not invented | Orders carry `tax_status='unresolved'`, `tax_amount=NULL`; UI says GST not applied |
| Explicit confirmation | `confirm_order` requires non-empty confirmation text and binds a summary hash |
| No duplicate orders | Confirming an already confirmed order returns the existing summary |
| Audit | Draft creation, confirmation, suppression create/remove, callbacks, complaints and call start are audited |
| Outbox | `order.confirmed` is enqueued in the same transaction as confirmation |
| Identity before history | `get_purchase_history` refuses unless identity is verified |
| No real calls | `ALLOW_REAL_CALLS=false`; telephony adapter remains mock; no PSTN provider is invoked |

---

## 3. Local verification evidence

### 3.1 Static checks

| Check | Result |
|---|---|
| `ruff check app scripts alembic` | Passed |
| `ruff format --check` | Passed |
| `mypy app` | Passed |
| `pytest -q` | 94 passed |
| `alembic check` | No new upgrade operations |
| Frontend `npm run lint` | Passed |
| Frontend `npm run typecheck` | Passed |
| Frontend `npm run build` | Passed |

### 3.2 Text-driven conversation test

Retailer R002, Hindi. The agent:

1. Greeted in Hindi.
2. Verified identity.
3. Retrieved profile and purchase history.
4. Added Parachute Coconut Oil 500 ml × 12 packs (P001, ₹176 each).
5. Added Saffola Gold 5 litre × 2 packs (P007, ₹820 each).
6. Read back the exact order state.
7. Confirmed after an explicit “Haan, order confirm kar dijiye”.
8. Emitted the confirmed order and `order.confirmed` outbox event.

Result: `MRO-20261209-B30E28`, 2 lines, 14 packs, subtotal ₹3,752, `tax_status=unresolved`.

A second end-to-end run through the browser console produced `MRO-20261209-CB2AB7` with the same two lines, 14 packs and ₹3,752, confirmed with the retailer’s words “Haan, order confirm kar dijiye.” The screenshot in the final review shows the confirmed panel. The identity chip now includes the retailer name, and the agent accepted a simple “haan” after the identity question.

### 3.3 Audio-driven test (real STT)

A 7-second Hindi utterance was synthesized, streamed as 16 kHz PCM over the WebSocket, and processed end to end.

Observed:

- STT transcript: correct Hindi text with product, pack and quantity.
- STT latency: ~0.85 s.
- Tool call: `set_order_item` P001 × 12, committed.
- Stock tool: 134 packs available in the 2026-11-20 snapshot.
- Agent reply text and audio returned.
- End of speech → first audio: ~2.9 s in that run.

After the first optimisation pass (2026-12-09), controlled text/voice runs measured:

| Turn type | End of speech → first audio |
|---|---:|
| Identity / discovery with preloaded brief | 0.7–1.3 s |
| Order line + stock check | 2.2–2.6 s |
| Confirmation | 1.7–3.0 s |
| Greeting (first audio) | ~1.0–1.6 s |

The improvement came from preloading the verified retailer brief, removing redundant context tool calls, a language-agnostic first-turn identity confirmation, 45-character TTS chunks synthesised in parallel, a 550 ms VAD silence window, and honest metrics that include the endpointing window. The <1 s target is met for simple turns, not for multi-tool order turns.

### 3.4 Suppression test

`POST /voice/sessions` for R001 (DNC) returned:

```json
{"error":{"code":"retailer_suppressed","message":"This retailer is on the do-not-call list. Suppression cannot be bypassed."}}
```

### 3.5 UI verification

The console was opened in a real browser at `http://localhost:3000`:

- Login succeeded with the local demo account.
- 100 retailers and dashboard loaded.
- R002 context showed Hindi, distributor D001, 10 purchase rows, 20 stock lines, 2026-11-20 snapshot warning.
- Starting a session produced the greeting and live transcript.
- A scenario chip created the draft order and rendered P001 × 12, ₹2,112 subtotal.
- Latency card showed 2,290 ms to first audio for that typed turn.

---

## 3.6 First latency and response-curation pass

Implemented after the initial end-to-end test:

- **Verified brief preloading:** after identity, `retailer_brief` computes top SKUs, lapsed SKU, preferences, last order, recommended replenishment and cross-sell, and snapshot stock. It is injected into the system prompt; profile/history tools are omitted.
- **Dynamic tool set:** `verify_identity` is omitted once verified; context tools are omitted when the brief exists.
- **Language-agnostic identity:** a clear affirmative to the greeting confirms identity on the first turn, even when the retailer replies in Gujarati or another script.
- **Box/carton guard:** “10 boxes” is not converted to 10 packs; all tools are withheld for that turn and the agent asks for sellable packs. A server-side guard also blocks `set_order_item` if the model tries.
- **Response style:** two short sentences, one question, no repeated read-back, natural Hinglish, Latin catalogue names.
- **Parallel TTS:** 45-character chunks are synthesised concurrently (max 3) and sent in order.
- **Honest latency:** typed turns measure from pipeline start rather than queue wait; voice turns measure from the last speech frame and include the VAD silence window.
- **DNC badge accuracy:** the retailer list queries active suppression entries, so a DNC request during a call updates the list immediately.

Measured effect: identity/discovery dropped from ~4.4 s to ~0.7–1.3 s; order-line turns are ~2.2–2.6 s; confirmation ~1.7–3.0 s. The box turn dropped to ~1.6 s and no longer creates an order.

---

## 3.7 Admin console and inbound caller identity

Added after the live-call review:

- **Admin route:** `/admin` is a separate operator surface with retailer master, create/edit, DNC actions, orders and the audit trail. The live console links to it; the demo login is shared.
- **Verification status:** retailers now carry `verified` or `provisional`. Workbook rows are verified; a retailer created from an unknown inbound caller is provisional until an operator checks it.
- **Inbound resolver:** `POST /api/v1/sales/inbound/resolve` normalises the caller number, matches organisation-scoped contacts, and returns the retailer or a no-match result. Unknown numbers can be provisioned only after identity capture; a name match returns candidates and requires explicit review before creation.
- **Duplicate protection:** one phone number maps to one retailer per organisation (`409 phone_already_linked` otherwise).
- **Audited edits:** create, update, inbound match and DNC changes write audit events with actor, before/after and timestamp. Editable fields are operational; authoritative fields (distributor name, GST, price effective date) stay out of the form until a source exists.
- **Migration:** `f3a1c9d2b7e4` adds `retailers.verification_status` with a `verified` default for existing rows.
- **Tests:** three integration tests cover create + link + audit, duplicate review + provisional creation, and the one-number-one-retailer rule. Total suite: 39 tests.

The resolver is currently driven from the admin console because there is no telephony gateway yet. When a DID is connected, the provider webhook will call the same service before opening the voice session.

---

## 3.8 Human intervention, concurrency and the golden set

Added on 2026-12-10:

- **Server-authoritative barge-in:** speech during playback cancels pending TTS and sends `control/stop_audio`; the browser flushes its queue and ignores late chunks until the next `speaking` state.
- **Operator takeover:** a `takeover` WebSocket message pauses the agent (`state=human`), ignores retailer turns, and resumes on release. The UI shows a takeover banner and disables the mic.
- **One active call per retailer:** a second attempt returns `409 call_in_progress`; stale active rows older than 30 minutes do not block. Different retailers can run concurrently.
- **Callback inbox:** `GET /sales/callbacks` plus an admin tab with status, due time and **Call now**. Due times are parsed, a scheduler marks due callbacks and emits a `callback.due` alert; claim/complete are audited.
- **Busy-line promise:** a full agent pool or an already-active retailer creates a priority callback in about two minutes and returns a spoken promise.
- **Call timer and callbacks KPI** in the live/admin consoles.
- **Order-line latency:** `set_order_item` now returns the stock snapshot with the line result, and `get_inventory` is withheld for that turn, removing a follow-up tool round.
- **Golden set:** 54 cases in `docs/testing/golden-set.json`, with a structure test. Current suite: **94 tests**.
- **Outbox reliability:** claim batch now uses the database clock, removing a flaky race caused by app/Postgres clock skew.
- **Atomic admission:** `create_call_session` serialises capacity per organisation with `pg_advisory_xact_lock`; a two-session test asserts only one takes the last slot.
- **Notifications:** an outbox consumer projects orders, callbacks, complaints, DNC changes and user creation into an in-app feed; `GET /sales/notifications` and `POST /sales/notifications/read-all`.
- **Order revision:** a stale read-back cannot confirm a changed order; replaying confirmation returns the same order with one outbox event.
- **Unified dashboard:** Queue, Campaigns, Retailers, Inbound, Callbacks, Orders, Playbooks, Compliance, Data quality and Audit in one shell, with queue filters and a retailer-preselecting Call link.
- **Language switching:** STT auto-detect, explicit language name/script detection, 11 Bulbul voices, `language` WebSocket event; Telugu switch verified live.
- **Typed interruption:** a new typed line during playback stops the current audio before it is queued.
- **Campaigns:** DNC-excluded browser-dialer audience, start/pause/close, next member, call/member linkage, auto-advance on call end.
- **Agent pool:** least-loaded inbound routing with per-agent concurrency ceilings and call-session agent tracking.
- **Monochrome shell:** the whole site is neutral; amber/rose/emerald are reserved for alerts, failures and confirmed states.
- **Streaming TTS:** Bulbul WebSocket with linear16 PCM, browser `AudioContext` scheduling and REST fallback; 238–259 ms first TTS chunk in the 2026-12-10 run.
- **Inbound DID bridge:** org-scoped number registry, Twilio voice webhook, signed media token, μ-law/PCM adapter and the same runner/tools. No live DID configured.
- **Monochrome operations shell:** neutral cards and white primary actions; amber/rose/emerald reserved for alerts, failures and confirmed states.
- **First TTS chunk:** split at ~30 characters; the measured effect is mixed and streaming remains the real fix.

---

## 4. Deliberate deviations from the Phase 3A design

These are recorded so the design and implementation do not silently diverge.

| Design | Implementation | Reason |
|---|---|---|
| `distributors.name NOT NULL` | `name` nullable + `name_status='pending_authoritative_source'` | The workbook has no names. Inventing one would violate the confirmed rule. The UI exposes the gap. |
| `retailer_distributor_assignments` history table | `retailers.distributor_id` direct FK | The workbook has one current mapping and no effective date. A history table adds no value for this demo; it remains the right model for manager reassignment. |
| `import_sheet_runs` and `import_issues` tables | Batch + raw rows + JSON report | Time-boxed prototype. Raw evidence and counts are preserved; a queryable issue table is a follow-up. |
| Orders deferred to Phase 7 | Orders implemented now | The challenge requires a confirmed structured order; without it the voice demo cannot be scored end to end. |
| Tax service boundary only | `tax_status='unresolved'`, no tax calculation | Preserves the “no invented GST” rule; the boundary is documented and ready for Phase 7. |
| Shelf-stock observation table | Not implemented | No shelf-stock source; capture rules remain open. The agent asks about stock but does not persist a shelf-stock observation yet. |
| Streaming STT/TTS | REST STT/TTS, WebSocket session transport | Working path first. Streaming provider APIs are the next latency optimisation. |
| Phone-level suppression | Retailer-level suppression only | No phone numbers exist. Schema has `phone_hash` for future use. |

No workbook, secret, or production telephony configuration was modified.

---

## 5. Residual risks

| Risk | Impact | Mitigation |
|---|---|---|
| Distributor name gap | Order/distributor handoff lacks a business name | Nullable name + explicit status; obtain registry before production |
| TTS variance | First audio sometimes >5 s | Measure per turn; move to streaming TTS; keep typed fallback |
| LLM tool-selection variance | Occasional extra or missed tool calls | Deterministic guards for order capture and confirmation; tool errors are structured |
| Echo on speakers | Mic may hear the agent and barge in | Browser echo cancellation; use headphones; manual Interrupt button |
| No PSTN approval | Cannot claim a phone call | Browser-session disclosure in UI and docs |
| Demo credentials in frontend | Not production-safe | Local synthetic demo only; replace before any deployment |
| Test data in local DB | Dashboard includes orders created during verification | Data is real (not fabricated); reset the local DB for a clean run if desired |
| Snapshot age | 2026-11-20 is historical | UI and agent never present it as live |

---

## 6. How to reproduce

See `README.md` for the full command sequence. Short version:

```powershell
docker compose up -d
cd backend
.venv\Scripts\alembic.exe upgrade head
$env:SEED_ADMIN_PASSWORD="MaricoDemo!2026"; .venv\Scripts\python.exe scripts\seed_admin.py
.venv\Scripts\python.exe scripts\import_workbook.py
$env:SARVAM_API_KEY="<key>"; $env:VOICE_ADAPTER="sarvam"; $env:LLM_ADAPTER="sarvam"
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:3000`.

---

## 7. Explicit scope confirmation

- This report does not claim a PSTN telephone call, production telephony, real recording, live OMS acknowledgement or a production GST calculation.
- The workbook remains read-only and unmodified.
- The Sarvam key is not in the repository.
- No business name, phone number, GST rate, pack conversion, live stock figure or shelf-stock value was invented.

