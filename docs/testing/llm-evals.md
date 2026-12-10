# LLM Behaviour Evals

- **Set:** `docs/testing/llm-eval-set.json`
- **Runner:** `backend/scripts/run_llm_evals.py`
- **Last run:** 2026-12-10
- **Result:** **6/6 passed**

## What these evals check

These are behavioural checks against the real Sarvam chat model and the real tool executor, not mocked unit tests. The runner creates a real browser voice session, sends typed turns over the same WebSocket the console uses, and scores:

- expected tool calls;
- forbidden tool calls;
- whether identity happens before an order;
- language events after a language choice or explicit switch;
- required or forbidden response phrases.

The audio/TTS path is not scored here; use `telephony_smoke.py` and the live browser for that.

## Cases

| ID | Retailer | Behaviour |
|---|---|---|
| LANG-01 | R010 | Opening language choice switches to Hindi |
| LANG-02 | R010 | Explicit “English mein bolo” switches to English |
| ID-01 | R002 | Identity verified before an order line |
| ID-02 | R003 | A different store name is not accepted as identity |
| QTY-01 | R004 | “10 box” does not create an order line; the agent asks for sellable packs |
| CB-01 | R005 | A callback request records a callback and does not create an order |

## Last result

```text
PASS LANG-01  tools: []  language: [hi-IN]
PASS LANG-02  tools: [verify_identity]  language: [hi-IN, en-IN]
PASS ID-01    tools: [verify_identity, set_order_item]
PASS ID-02    tools: [verify_identity]  (no order)
PASS QTY-01   tools: [verify_identity]  (no order; asks for packs)
PASS CB-01    tools: [verify_identity, record_callback, end_call]

6/6 passed (100%)
```

## Run

Start a backend on a free port (the eval creates real call sessions):

```powershell
cd backend
$env:SARVAM_API_KEY = "<key>"
$env:VOICE_ADAPTER = "sarvam"
$env:LLM_ADAPTER = "sarvam"
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8001
```

Then in another terminal:

```powershell
backend\.venv\Scripts\python.exe backend\scripts\run_llm_evals.py `
  --base http://127.0.0.1:8001
```

Run one case:

```powershell
backend\.venv\Scripts\python.exe backend\scripts\run_llm_evals.py `
  --base http://127.0.0.1:8001 --case ID-01 LANG-02
```

## Why the score is not a unit test

LLM output is probabilistic. A case is a behavioural expectation, not an exact string match. The runner fails on a missing tool, forbidden tool, wrong language event, or a missing required phrase. Keep the set small and run it after prompt, tool or language changes; do not gate every commit on a live model call.

## Next eval work

- Add more golden cases for price questions, stock-outs, complaints, DNC, order changes and callback times.
- Add a deterministic mock-model replay so CI can test the harness without Sarvam cost.
- Track pass rate across prompt versions and keep the last result in this file.
