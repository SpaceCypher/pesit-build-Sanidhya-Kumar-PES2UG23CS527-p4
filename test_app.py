import unittest

from app import app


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
        self.assertEqual((r["serviceable"], r["cod_allowed"], r["max_cod"]), (True, False, 0))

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
                  "pincode=560020&cod_amount=nan", "pincode=560020&cod_amount=inf"]:
            self.assertEqual(self.get(q).status_code, 400, q)


if __name__ == "__main__":
    unittest.main()
