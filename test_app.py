import tempfile
import unittest
from pathlib import Path

from app import app, check, load_rules


class ServiceabilityTest(unittest.TestCase):
    def get(self, query):
        return app.test_client().get(f"/serviceability?{query}")

    def test_happy_path(self):
        r = self.get("pincode=560020&cod_amount=1200").get_json()
        self.assertEqual((r["serviceable"], r["cod_allowed"], r["reason"]), (True, True, None))

    def test_amount_over_limit(self):
        r = self.get("pincode=560020&cod_amount=5001").get_json()
        self.assertTrue(r["serviceable"])
        self.assertFalse(r["cod_allowed"])
        self.assertIn("exceeds", r["reason"])

    def test_limit_is_inclusive(self):
        self.assertTrue(self.get("pincode=560020&cod_amount=5000").get_json()["cod_allowed"])

    def test_cod_disabled(self):
        r = self.get("pincode=560014&cod_amount=100").get_json()
        self.assertEqual((r["serviceable"], r["cod_allowed"]), (True, False))

    def test_not_serviceable(self):
        r = self.get("pincode=560056&cod_amount=100").get_json()
        self.assertEqual((r["serviceable"], r["cod_allowed"]), (False, False))

    def test_unknown_pincode(self):
        r = self.get("pincode=110001&cod_amount=100")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()["reason"], "pincode not in coverage list")

    def test_duplicate_411001_is_most_restrictive(self):
        r = self.get("pincode=411001&cod_amount=100").get_json()
        self.assertEqual((r["serviceable"], r["cod_allowed"], r["max_cod"]), (True, False, None))

    def test_blank_max_cod_denies_cod(self):
        r = self.get("pincode=411045&cod_amount=1").get_json()
        self.assertFalse(r["cod_allowed"])
        self.assertIn("limit not configured", r["reason"])

    def test_not_serviceable_overrides_cod_flag(self):
        r = self.get("pincode=560999&cod_amount=100").get_json()
        self.assertEqual((r["serviceable"], r["cod_allowed"]), (False, False))

    def test_missing_amount_checks_cod_availability(self):
        self.assertTrue(self.get("pincode=560020").get_json()["cod_allowed"])

    def test_bad_inputs_400(self):
        for q in ["pincode=abc", "pincode=56002", "pincode=060020", "",
                  "pincode=560020&cod_amount=-5", "pincode=560020&cod_amount=x",
                  "pincode=560020&cod_amount=nan", "pincode=560020&cod_amount=inf",
                  "pincode=560020&cod_amount=1e3", "pincode=560020&cod_amount=10.123",
                  "pincode=5%D9%A2%D9%A3456"]:  # Arabic-Indic digits
            self.assertEqual(self.get(q).status_code, 400, q)

    def test_decimal_amount(self):
        self.assertTrue(self.get("pincode=560020&cod_amount=4999.99").get_json()["cod_allowed"])
        self.assertFalse(self.get("pincode=560020&cod_amount=5000.01").get_json()["cod_allowed"])

    def test_zero_amount(self):
        self.assertTrue(self.get("pincode=560020&cod_amount=0").get_json()["cod_allowed"])

    def test_empty_amount_treated_as_missing(self):
        self.assertTrue(self.get("pincode=560020&cod_amount=").get_json()["cod_allowed"])

    def test_pincode_whitespace_trimmed(self):
        self.assertTrue(self.get("pincode=%20560020%20").get_json()["serviceable"])

    def test_response_shape(self):
        r = self.get("pincode=560020&cod_amount=1")
        self.assertEqual(r.content_type, "application/json")
        self.assertEqual(set(r.get_json()),
                         {"pincode", "city", "serviceable", "cod_allowed", "max_cod", "reason"})

    def test_reason_always_set_when_any_answer_is_no(self):
        rules = load_rules()
        for pin in rules:
            for amt in (None, 0, 1, 10_000, 1_000_000):
                r = check(rules, pin, amt)
                if not (r["serviceable"] and r["cod_allowed"]):
                    self.assertTrue(r["reason"], (pin, amt))
                else:
                    self.assertIsNone(r["reason"], (pin, amt))

    def test_unknown_route_404(self):
        self.assertEqual(app.test_client().get("/nope").status_code, 404)

    def test_amount_just_over_limit_not_rounded(self):
        # float(5000.0000000000001) == 5000.0 used to approve this
        self.assertEqual(self.get("pincode=560020&cod_amount=5000.0000000000001").status_code, 400)
        self.assertFalse(self.get("pincode=560020&cod_amount=5000.01").get_json()["cod_allowed"])

    def test_max_cod_hidden_when_cod_not_offered(self):
        for pin in ("560023", "560014", "411045", "411001", "110001"):
            self.assertIsNone(self.get(f"pincode={pin}&cod_amount=1").get_json()["max_cod"], pin)

    def test_max_cod_shown_when_cod_offered(self):
        self.assertEqual(self.get("pincode=560020&cod_amount=1").get_json()["max_cod"], 5000)
        self.assertEqual(self.get("pincode=560020&cod_amount=9000").get_json()["max_cod"], 5000)


class LoadRulesTest(unittest.TestCase):
    def write_csv(self, body: str) -> Path:
        f = tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False)
        f.write("pincode,city,serviceable,cod_allowed,max_cod\n" + body)
        f.close()
        self.addCleanup(Path(f.name).unlink)
        return Path(f.name)

    def test_real_csv_loads_every_unique_pincode(self):
        self.assertEqual(len(load_rules()), 28)  # 29 rows, 411001 duplicated

    def test_whitespace_and_lowercase_flags(self):
        rules = load_rules(self.write_csv(" 560001 , Bengaluru , y , y , 500 \n"))
        self.assertEqual(rules["560001"],
                         {"city": "Bengaluru", "serviceable": True, "cod_allowed": True, "max_cod": 500})

    def test_duplicate_merge_keeps_lowest_limit(self):
        rules = load_rules(self.write_csv("560001,B,Y,Y,900\n560001,B,Y,Y,500\n"))
        self.assertEqual(rules["560001"]["max_cod"], 500)

    def test_duplicate_merge_blank_limit_wins(self):
        rules = load_rules(self.write_csv("560001,B,Y,Y,500\n560001,B,Y,Y,\n"))
        self.assertIsNone(rules["560001"]["max_cod"])

    def test_duplicate_merge_any_n_wins(self):
        rules = load_rules(self.write_csv("560001,B,Y,Y,500\n560001,B,N,Y,500\n"))
        self.assertFalse(rules["560001"]["serviceable"])


if __name__ == "__main__":
    unittest.main()
