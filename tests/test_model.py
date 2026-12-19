import json
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from private_equity_waterfall.model import fund_from_dict, load_fund, validate

D = Decimal
ROOT = Path(__file__).resolve().parents[1]


def base_dict():
    return {
        "name": "Test Fund",
        "currency": "SGD",
        "called_capital": 100,
        "total_proceeds": 150,
        "holding_years": 3,
        "terms": {"hurdle_rate": 0.08, "carry_rate": 0.2, "catch_up_rate": 1.0},
        "investors": [{"name": "A", "contribution": 60},
                      {"name": "B", "contribution": 40}],
    }


class TestModel(unittest.TestCase):
    def test_sample_file_loads_and_validates(self):
        fund = load_fund(ROOT / "data" / "sample_fund.json")
        self.assertEqual(validate(fund), [])
        self.assertEqual(fund.called_capital, D("50000000"))
        self.assertEqual(len(fund.investors), 4)

    def test_defaults(self):
        data = base_dict()
        del data["terms"]
        fund = fund_from_dict(data)
        self.assertEqual(fund.terms.hurdle_rate, D("0.08"))
        self.assertEqual(fund.terms.carry_rate, D("0.2"))

    def test_contributions_must_match_capital(self):
        data = base_dict()
        data["investors"][0]["contribution"] = 70
        problems = validate(fund_from_dict(data))
        self.assertTrue(any("contributions add" in p for p in problems))

    def test_duplicate_investor_names(self):
        data = base_dict()
        data["investors"][1]["name"] = "A"
        problems = validate(fund_from_dict(data))
        self.assertTrue(any("unique" in p for p in problems))

    def test_catch_up_rate_must_beat_carry(self):
        data = base_dict()
        data["terms"]["catch_up_rate"] = 0.2
        problems = validate(fund_from_dict(data))
        self.assertTrue(any("never catch up" in p for p in problems))

    def test_no_catch_up_is_allowed(self):
        data = base_dict()
        data["terms"]["catch_up_rate"] = 0
        self.assertEqual(validate(fund_from_dict(data)), [])

    def test_bad_rates(self):
        data = base_dict()
        data["terms"]["hurdle_rate"] = 1.5
        problems = validate(fund_from_dict(data))
        self.assertTrue(any("hurdle_rate" in p for p in problems))

    def test_negative_proceeds(self):
        data = base_dict()
        data["total_proceeds"] = -5
        problems = validate(fund_from_dict(data))
        self.assertTrue(any("total_proceeds" in p for p in problems))

    def test_bad_compounding(self):
        data = base_dict()
        data["terms"]["pref_compounding"] = "weekly"
        problems = validate(fund_from_dict(data))
        self.assertTrue(any("pref_compounding" in p for p in problems))

    def test_not_a_number(self):
        data = base_dict()
        data["called_capital"] = "lots"
        with self.assertRaises(ValueError):
            fund_from_dict(data)

    def test_bad_json_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "fund.json"
            path.write_text("{not json", encoding="utf-8")
            with self.assertRaises(ValueError):
                load_fund(path)

    def test_json_round_trip_shape(self):
        data = json.loads(json.dumps(base_dict()))
        self.assertEqual(validate(fund_from_dict(data)), [])


if __name__ == "__main__":
    unittest.main()
