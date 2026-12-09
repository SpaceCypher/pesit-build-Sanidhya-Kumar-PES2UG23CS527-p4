# Pincode serviceability API

One endpoint that tells a seller, before booking a shipment, whether we deliver to a pincode and whether cash on
delivery (COD) is allowed for the order amount. Data comes from `p4_pincodes.csv` in this repo.

**Try it live:** https://shadow-fax-assignment.vercel.app/serviceability?pincode=560020&cod_amount=1200

Submission notes (assumptions, the AI mistake, the bug, next steps): **[SUBMIT.md](SUBMIT.md)**.
Design and decisions: [plan.md](plan.md).

## Run locally

```
pip install -r requirements.txt && python app.py
```

Open http://127.0.0.1:5050/serviceability?pincode=560020&cod_amount=1200 (set `PORT` to change the port).

## API

`GET /serviceability?pincode=<6 digits>&cod_amount=<rupees, optional>`

```json
{"pincode":"560020","city":"Bengaluru","serviceable":true,"cod_allowed":true,"max_cod":5000,"reason":null}
```

- `reason` explains any "no", e.g. `"COD amount exceeds limit of 5000"` or `"pincode not serviceable"`.
- `max_cod` is `null` when COD isn't offered at that pincode.
- An unknown pincode returns `200` with `serviceable: false`. Bad input returns `400` with `{"error": ...}`.

## Tests

```
python -m pytest -q
```

`test_app.py` has the unit tests. `test_e2e.py` starts the real server and calls it over HTTP.

## Files

| File | What it is |
|---|---|
| `app.py` | CSV loader, decision logic, Flask route |
| `p4_pincodes.csv` | Pincode data |
| `test_app.py`, `test_e2e.py` | Tests |
| `SUBMIT.md` | Submission write-up |
| `plan.md` | Architecture, request flow, decisions |
