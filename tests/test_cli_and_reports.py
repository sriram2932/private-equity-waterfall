import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from decimal import Decimal
from pathlib import Path

from private_equity_waterfall.cli import main
from private_equity_waterfall.model import load_fund
from private_equity_waterfall.report import (
    result_csv,
    result_json,
    result_markdown,
    result_text,
    sensitivity_csv,
    sensitivity_markdown,
)
from private_equity_waterfall.waterfall import run_waterfall, sensitivity

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = str(ROOT / "data" / "sample_fund.json")


def run_cli(argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main(argv)
    return code, out.getvalue(), err.getvalue()


class TestReports(unittest.TestCase):
    def setUp(self):
        self.result = run_waterfall(load_fund(SAMPLE))

    def test_text_report_has_key_numbers(self):
        text = result_text(self.result)
        self.assertIn("82,000,000.00", text)
        self.assertIn("Clawback due", text)
        self.assertIn("500,000.00", text)

    def test_markdown_report(self):
        text = result_markdown(self.result)
        self.assertIn("| GP catch-up |", text)
        self.assertIn("Pension fund LP", text)

    def test_csv_report(self):
        text = result_csv(self.result)
        self.assertIn("tier,total,to_lp,to_gp,note", text)
        self.assertIn("Total,90000000.00,82000000.00,8000000.00", text)

    def test_json_report(self):
        data = json.loads(result_json(self.result))
        self.assertEqual(data["gp_total"], 8000000.0)
        self.assertEqual(data["clawback_due"], 500000.0)
        self.assertEqual(len(data["tiers"]), 4)
        self.assertEqual(len(data["investors"]), 4)

    def test_sensitivity_reports(self):
        rows = sensitivity(load_fund(SAMPLE), [Decimal("1.6"), Decimal("2.0")])
        self.assertIn("656283.85", sensitivity_csv(rows))
        self.assertIn("| 2.0x |", sensitivity_markdown("SGD", rows))


class TestCli(unittest.TestCase):
    def test_run(self):
        code, out, _ = run_cli(["run", SAMPLE])
        self.assertEqual(code, 0)
        self.assertIn("Waterfall for", out)

    def test_run_json(self):
        code, out, _ = run_cli(["run", SAMPLE, "--format", "json"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["lp_total"], 82000000.0)

    def test_run_proceeds_override(self):
        code, out, _ = run_cli(["run", SAMPLE, "--proceeds", "65000000"])
        self.assertEqual(code, 0)
        self.assertIn("no carried interest", out)

    def test_fail_on_clawback(self):
        code, _, _ = run_cli(["run", SAMPLE, "--fail-on-clawback"])
        self.assertEqual(code, 1)

    def test_sensitivity(self):
        code, out, _ = run_cli(["sensitivity", SAMPLE, "--multiples", "1.0,2.0"])
        self.assertEqual(code, 0)
        self.assertIn("Eff. carry", out)

    def test_sensitivity_bad_multiples(self):
        code, _, _ = run_cli(["sensitivity", SAMPLE, "--multiples", "abc"])
        self.assertEqual(code, 2)

    def test_compare(self):
        code, out, _ = run_cli(["compare", SAMPLE])
        self.assertEqual(code, 0)
        self.assertIn("No catch-up", out)
        self.assertIn("-5,868,743.23", out)

    def test_breakeven(self):
        code, out, _ = run_cli(["breakeven", SAMPLE])
        self.assertEqual(code, 0)
        self.assertIn("86,679,645.19", out)

    def test_validate(self):
        code, out, _ = run_cli(["validate", SAMPLE])
        self.assertEqual(code, 0)
        self.assertIn("is valid", out)

    def test_missing_file(self):
        code, _, err = run_cli(["run", "no-such-fund.json"])
        self.assertEqual(code, 2)
        self.assertIn("error", err)


if __name__ == "__main__":
    unittest.main()
