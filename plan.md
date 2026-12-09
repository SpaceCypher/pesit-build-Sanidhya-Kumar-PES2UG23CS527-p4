# Plan: P4 Pincode Serviceability API

## Goal
`GET /serviceability?pincode=560034&cod_amount=1200` → JSON: is the pincode serviceable, is COD allowed
for that amount, and a reason when either answer is no. Data loads from `p4_pincodes.csv` in the repo.

## Architecture (deliberately small)
```
p4_pincodes.csv ──load once at startup──> dict[pincode -> Rule] ──> GET /serviceability ──> JSON
```
| File | Role |
|---|---|
| `app.py` | CSV loader (`load_rules`), decision logic (`check`), Flask route |
| `test_app.py` | Unit tests via the Flask test client: each data problem, validation rule and CSV-loading case |
| `test_e2e.py` | End-to-end: starts `app.py` as a real process (free port via `PORT`, run from another directory) and calls it over HTTP |
| `requirements.txt` | pinned `flask` and `pytest` |
| `SUBMIT.md` | the five required sections |

Why not more: one endpoint over 29 rows. No DB, cache layer, service classes or Docker. Loading the CSV into a dict
at startup makes every lookup O(1). Flask because the brief suggests it and it is one file.

## Request flow
1. Validate `pincode`: exactly 6 ASCII digits (`[0-9]`, since `\d` also matches non-ASCII digits), first digit 1–9. Otherwise **400**.
2. Validate `cod_amount` (optional): ASCII digits with at most 2 decimals, parsed as `Decimal` (a float would round
   5000.0000000000001 down to 5000). Otherwise **400**.
3. Look up the pincode. If it is missing → 200, `serviceable=false`, reason "pincode not in coverage list".
4. If `serviceable=N` → `serviceable=false`, `cod_allowed=false`.
5. If `cod_allowed=N` → `cod_allowed=false`, reason "COD not offered at this pincode".
6. If `max_cod` is blank → `cod_allowed=false`, reason "COD limit not configured".
7. If `cod_amount > max_cod` → `cod_allowed=false`, reason "COD amount exceeds limit of N".
8. Otherwise both are true and `reason=null`.

Response shape:
```json
{"pincode":"560020","city":"Bengaluru","serviceable":true,"cod_allowed":true,"max_cod":5000,"reason":null}
```

## Decisions on data problems (found by reading the CSV)
| Row(s) | Problem | Decision | Why |
|---|---|---|---|
| `411001` twice (Y,Y,10000 / Y,N,0) | Conflicting duplicates | Merge to the **most restrictive**: serviceable only if all rows say Y, COD only if all rows say Y, `max_cod` = the minimum (a blank limit wins, because unknown = deny) | A wrong "yes" on COD costs money (failed or unpaid deliveries). A wrong "no" only pushes the order to prepaid. |
| `411045` (Y,Y,blank) | COD allowed but no limit | Treat as COD **not** allowed, with reason "COD limit not configured" | Never assume an unlimited cap |
| `560023`, `560999` (N,Y,…) | Not serviceable, but COD = Y | Not serviceable means COD is false | You can't collect cash where you don't deliver |
| any | Whitespace or lowercase y/n | Strip and uppercase while loading | Cheap defense |

## Other assumptions
- `cod_amount == max_cod` is allowed (the limit is inclusive).
- If `cod_amount` is omitted, `cod_allowed` means "COD is offered here at all" and the amount check is skipped.
- `cod_amount=0` counts as a valid COD amount, not a prepaid order.
- An unknown pincode returns 200 with `serviceable=false`, not 404. "We don't deliver there" is a valid answer, not an error.
- Bad input returns 400 with `{"error": ...}`.
- `max_cod` is returned only when COD is offered at the pincode; otherwise it is `null`, so it can't be misread as a usable limit.
- The CSV is read once at startup, so editing it needs a restart.
- The CSV path is resolved relative to `app.py`, so it works from any working directory.

## Checks
`python -m pytest -q` runs unit tests (`test_app.py`) and an end-to-end test (`test_e2e.py`). The E2E test boots
`app.py` as a real process from another directory on a free port (`PORT` env var) and calls it over HTTP. Together they cover: a happy path, an amount over the limit, the inclusive boundary, a pincode with COD
disabled, a non-serviceable pincode, an unknown pincode, the merged 411001 duplicate, the blank limit on 411045, the
560999 contradiction, bad pincode/amount → 400, and a missing amount.

## Commit plan (at least 3 commits required)
What actually happened (8 commits):
1. `chore: add data, problem statement and plan`
2. `feat: add serviceability endpoint with CSV loader`
3. `test: cover data quirks and input validation`
4. `fix: move dev server off port 5000 used by AirPlay`
5. `fix: treat blank COD limit as strictest when merging duplicates`
6. `test: add unit edge cases and end-to-end HTTP tests`
7. `fix: exact COD amount check, ASCII pincodes, hide unusable max_cod` (from the Codex review)
8. `docs: add SUBMIT.md`

## End state
- Run: `pip install -r requirements.txt && python app.py`
- Try: http://127.0.0.1:5050/serviceability?pincode=560020&cod_amount=1200
- Public repo `pesit-build-<name>-<id>-p4`, pushed before 2:45 PM.

## With more time
Hot-reload the CSV when it changes, add a batch endpoint for many pincodes, structured logs and metrics,
validate the CSV in CI (duplicates and blanks fail the build), and deploy to a public URL.
