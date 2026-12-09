# P4: Pincode serviceability API

Overview, API reference and file layout: [README.md](README.md). Design decisions: [plan.md](plan.md).

## How to run

**Live (no setup), open in a browser:**
**https://shadow-fax-assignment.vercel.app/serviceability?pincode=560020&cod_amount=1200**

**Locally:**

```
pip install -r requirements.txt && python app.py
```

Then open: **http://127.0.0.1:5050/serviceability?pincode=560020&cod_amount=1200**

Tests (unit + end-to-end over real HTTP): `python -m pytest -q`

## Assumptions I made

- **Pincode** is 6 ASCII digits and can't start with 0. Surrounding spaces are trimmed. Anything else returns `400`.
- **`cod_amount`** is in rupees with at most 2 decimals. Negative values, `nan`, `inf` and `1e3` return `400`. `0` is valid.
- If `cod_amount` is missing, the answer is just "is COD offered here at all".
- **The COD limit is inclusive.** At 560020, ₹5000 is allowed and ₹5000.01 is not.
- **An unknown pincode** returns `200` with `serviceable: false` ("not in coverage list"), not `404`. "We don't deliver there" is an answer, not an error.
- **Not serviceable means no COD**, even when the CSV says `cod_allowed=Y` (560023, 560999).
- **A blank `max_cod` means no COD** (411045). I don't treat a missing limit as unlimited.
- **Duplicate rows are merged so the stricter value wins** (411001 has `Y,Y,10000` and `Y,N,0`): any `N` wins, the lowest limit wins, and a blank limit wins. The reason: a wrong "yes" on COD costs money, while a wrong "no" only pushes the seller to prepaid.
- **`max_cod` is only returned when COD is offered**, otherwise it's `null`, so a caller can't read 25000 on a non-serviceable pincode as a usable limit.
- The CSV is loaded once at startup from the repo folder, relative to `app.py`. Editing it needs a restart.

## One thing the AI got wrong and how I caught it

The AI parsed `cod_amount` with `float()`. Floats round, so `cod_amount=5000.0000000000001` became exactly `5000.0`
and was **approved** at a pincode with a ₹5000 limit. I caught it by having a second AI (Codex) review the code
cold, then reproduced the bug myself with curl before trusting it. Fix: accept at most 2 decimals and compare
with `Decimal`. A regression test covers it now.

## One bug I hit and how I fixed it

The first time I ran the server, every request returned **403 with an empty body**, even though the unit tests
passed. `lsof -iTCP:5000` showed macOS **ControlCenter (AirPlay Receiver)** was already listening on port 5000, so
my requests never reached Flask. Port 8000 was also taken by another process. I moved the app to **5050** and made
it overridable with a `PORT` env var, which the end-to-end test uses to pick a free port.

## What I would do with more time

- Validate the CSV when it loads, and in CI: fail on duplicate pincodes, blank limits or contradictory flags,
  instead of resolving them silently at runtime.
- Reload the data when the CSV changes, without a restart.
- A batch endpoint (many pincodes per call) for sellers booking in bulk.
- Structured request logs and metrics (e.g. rate of "COD denied" by reason).
- Add a custom domain and uptime monitoring for the deployed API.
