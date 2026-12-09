import csv
import os
import re
from pathlib import Path
from typing import Any

from flask import Flask, jsonify, request

CSV_PATH = Path(__file__).parent / "p4_pincodes.csv"
PINCODE_RE = re.compile(r"^[1-9]\d{5}$")


def load_rules(path: Path = CSV_PATH) -> dict[str, dict[str, Any]]:
    rules: dict[str, dict[str, Any]] = {}
    with open(path, newline="") as f:
        for row in csv.DictReader(f):
            pin = row["pincode"].strip()
            raw_max = (row["max_cod"] or "").strip()
            new = {
                "city": row["city"].strip(),
                "serviceable": row["serviceable"].strip().upper() == "Y",
                "cod_allowed": row["cod_allowed"].strip().upper() == "Y",
                "max_cod": int(raw_max) if raw_max else None,
            }
            old = rules.get(pin)
            if old:  # duplicate rows: keep the most restrictive answer
                new = {
                    "city": old["city"],
                    "serviceable": old["serviceable"] and new["serviceable"],
                    "cod_allowed": old["cod_allowed"] and new["cod_allowed"],
                    # blank limit = unknown = strictest, so it wins the merge
                    "max_cod": None if None in (old["max_cod"], new["max_cod"])
                    else min(old["max_cod"], new["max_cod"]),
                }
            rules[pin] = new
    return rules


def check(rules: dict[str, dict[str, Any]], pincode: str, cod_amount: float | None) -> dict[str, Any]:
    rule = rules.get(pincode)
    out = {"pincode": pincode, "city": None, "serviceable": False,
           "cod_allowed": False, "max_cod": None, "reason": None}
    if rule is None:
        out["reason"] = "pincode not in coverage list"
        return out
    out.update(city=rule["city"], max_cod=rule["max_cod"])
    if not rule["serviceable"]:
        out["reason"] = "pincode not serviceable"
    elif not rule["cod_allowed"]:
        out.update(serviceable=True, reason="COD not offered at this pincode")
    elif rule["max_cod"] is None:
        out.update(serviceable=True, reason="COD limit not configured for this pincode")
    elif cod_amount is not None and cod_amount > rule["max_cod"]:
        out.update(serviceable=True, reason=f"COD amount exceeds limit of {rule['max_cod']}")
    else:
        out.update(serviceable=True, cod_allowed=True)
    return out


app = Flask(__name__)
RULES = load_rules()


@app.get("/serviceability")
def serviceability() -> Any:
    pincode = (request.args.get("pincode") or "").strip()
    if not PINCODE_RE.match(pincode):
        return jsonify(error="pincode must be 6 digits and not start with 0"), 400
    raw_amount = request.args.get("cod_amount")
    cod_amount = None
    if raw_amount not in (None, ""):
        try:
            cod_amount = float(raw_amount)
        except ValueError:
            cod_amount = -1
        if not (cod_amount >= 0 and cod_amount != float("inf")):  # also rejects nan
            return jsonify(error="cod_amount must be a non-negative number"), 400
    return jsonify(check(RULES, pincode, cod_amount))


if __name__ == "__main__":
    app.run(port=int(os.environ.get("PORT", 5050)))  # 5000 is taken by macOS AirPlay Receiver
