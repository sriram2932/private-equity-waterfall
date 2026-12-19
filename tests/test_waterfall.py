import unittest
from decimal import Decimal

from private_equity_waterfall.model import Fund, Investor, Terms
from private_equity_waterfall.waterfall import (
    breakeven_proceeds,
    catch_up_size,
    preferred_return,
    run_waterfall,
    sensitivity,
    term_variants,
)

D = Decimal


def sample_fund(**overrides):
    fund = Fund(
        name="Test Fund",
        currency="SGD",
        called_capital=D("50000000"),
        total_proceeds=D("90000000"),
        holding_years=6,
        terms=Terms(),
        investors=[
            Investor("A", D("20000000")),
            Investor("B", D("15000000")),
            Investor("C", D("10000000")),
            Investor("D", D("5000000")),
        ],
    )
    for key, value in overrides.items():
        setattr(fund, key, value)
    return fund


class TestPreferredReturn(unittest.TestCase):
    def test_compound_six_years(self):
        pref = preferred_return(D("50000000"), Terms(), 6)
        self.assertEqual(pref, D("29343716.15"))

    def test_simple(self):
        terms = Terms(pref_compounding="simple")
        self.assertEqual(preferred_return(D("100"), terms, 2), D("16.00"))

    def test_zero_hurdle(self):
        terms = Terms(hurdle_rate=D("0"))
        self.assertEqual(preferred_return(D("100"), terms, 5), D("0.00"))

    def test_one_year(self):
        self.assertEqual(preferred_return(D("100"), Terms(), 1), D("8.00"))


class TestCatchUpSize(unittest.TestCase):
    def test_full_catch_up_is_quarter_of_pref(self):
        total, gp = catch_up_size(D("100"), Terms())
        self.assertEqual(total, D("25.00"))
        self.assertEqual(gp, D("25.00"))

    def test_partial_catch_up_rate(self):
        terms = Terms(catch_up_rate=D("0.8"))
        total, gp = catch_up_size(D("100"), terms)
        # GP ends with 20% of pref plus tier: 26.67 of 133.33.
        self.assertEqual(total, D("33.33"))
        self.assertEqual(gp, D("26.66"))

    def test_no_catch_up(self):
        terms = Terms(catch_up_rate=D("0"))
        self.assertEqual(catch_up_size(D("100"), terms), (D("0.00"), D("0.00")))


class TestWaterfall(unittest.TestCase):
    def test_sample_fund_totals(self):
        result = run_waterfall(sample_fund())
        self.assertEqual(result.lp_total, D("82000000.00"))
        self.assertEqual(result.gp_total, D("8000000.00"))
        self.assertEqual(result.effective_carry_pct, D("20.00"))
        self.assertTrue(result.hurdle_cleared)
        self.assertTrue(result.catch_up_complete)

    def test_tiers_add_to_proceeds(self):
        result = run_waterfall(sample_fund())
        self.assertEqual(
            sum(t.total for t in result.tiers), result.total_proceeds
        )
        for tier in result.tiers:
            self.assertEqual(tier.to_lp + tier.to_gp, tier.total)

    def test_loss_means_no_carry(self):
        result = run_waterfall(sample_fund(total_proceeds=D("40000000")))
        self.assertEqual(result.gp_total, D("0.00"))
        self.assertEqual(result.lp_total, D("40000000.00"))
        self.assertIsNone(result.effective_carry_pct)
        self.assertEqual(result.lp_profit, D("-10000000.00"))

    def test_profit_below_hurdle_means_no_carry(self):
        result = run_waterfall(sample_fund(total_proceeds=D("65000000")))
        self.assertEqual(result.gp_total, D("0.00"))
        self.assertFalse(result.hurdle_cleared)
        self.assertEqual(result.effective_carry_pct, D("0.00"))

    def test_partial_catch_up(self):
        result = run_waterfall(sample_fund(total_proceeds=D("80000000")))
        self.assertEqual(result.gp_total, D("656283.85"))
        self.assertEqual(result.lp_total, D("79343716.15"))
        self.assertFalse(result.catch_up_complete)
        self.assertEqual(result.effective_carry_pct, D("2.19"))

    def test_lp_flat_inside_catch_up(self):
        at_16 = run_waterfall(sample_fund(), proceeds=D("80000000"))
        at_17 = run_waterfall(sample_fund(), proceeds=D("85000000"))
        self.assertEqual(at_16.lp_total, at_17.lp_total)
        self.assertEqual(at_17.gp_total - at_16.gp_total, D("5000000.00"))

    def test_no_catch_up_pays_gp_far_less(self):
        fund = sample_fund()
        fund.terms = Terms(catch_up_rate=D("0"))
        result = run_waterfall(fund)
        self.assertEqual(result.gp_total, D("2131256.77"))

    def test_full_catch_up_equals_no_hurdle_once_complete(self):
        variants = dict(term_variants(sample_fund()))
        as_written = run_waterfall(variants["Terms as written"])
        no_hurdle = run_waterfall(variants["No hurdle, no catch-up"])
        self.assertEqual(as_written.gp_total, no_hurdle.gp_total)

    def test_moic_and_irr(self):
        result = run_waterfall(sample_fund())
        self.assertEqual(result.gross_moic, D("1.8000"))
        self.assertEqual(result.net_moic, D("1.6400"))
        self.assertAlmostEqual(result.gross_irr_pct, 10.29, places=2)
        self.assertAlmostEqual(result.net_irr_pct, 8.59, places=2)

    def test_clawback(self):
        result = run_waterfall(sample_fund(interim_carry_paid=D("8500000")))
        self.assertEqual(result.clawback_due, D("500000.00"))

    def test_no_clawback_when_underpaid(self):
        result = run_waterfall(sample_fund(interim_carry_paid=D("1000000")))
        self.assertEqual(result.clawback_due, D("0.00"))

    def test_zero_proceeds(self):
        result = run_waterfall(sample_fund(total_proceeds=D("0")))
        self.assertEqual(result.lp_total, D("0.00"))
        self.assertIsNone(result.net_irr_pct)

    def test_negative_proceeds_rejected(self):
        with self.assertRaises(ValueError):
            run_waterfall(sample_fund(), proceeds=D("-1"))


class TestInvestors(unittest.TestCase):
    def test_pro_rata_shares(self):
        result = run_waterfall(sample_fund())
        self.assertEqual(result.investors[0].distributions, D("32800000.00"))
        self.assertEqual(result.investors[0].share_pct, D("40.00"))
        self.assertEqual(result.investors[3].profit, D("3200000.00"))
        total = sum(s.distributions for s in result.investors)
        self.assertEqual(total, result.lp_total)

    def test_rounding_residue_keeps_total_exact(self):
        fund = Fund(
            name="Odd Fund", currency="SGD", called_capital=D("300"),
            total_proceeds=D("1000"), holding_years=1,
            terms=Terms(hurdle_rate=D("0"), catch_up_rate=D("0")),
            investors=[Investor("A", D("100")), Investor("B", D("100")),
                       Investor("C", D("100"))],
        )
        result = run_waterfall(fund)
        total = sum(s.distributions for s in result.investors)
        self.assertEqual(total, result.lp_total)


class TestSensitivityAndBreakeven(unittest.TestCase):
    def test_sensitivity_rows(self):
        rows = sensitivity(sample_fund(), [D("1.0"), D("1.6"), D("2.0")])
        self.assertEqual(rows[0].gp_total, D("0.00"))
        self.assertEqual(rows[1].gp_total, D("656283.85"))
        self.assertEqual(rows[2].gp_total, D("10000000.00"))
        self.assertEqual(rows[2].net_moic, D("1.8000"))

    def test_sensitivity_rejects_negative(self):
        with self.assertRaises(ValueError):
            sensitivity(sample_fund(), [D("-1")])

    def test_breakeven_points(self):
        points = breakeven_proceeds(sample_fund())
        self.assertEqual(points["return_of_capital"], D("50000000.00"))
        self.assertEqual(points["hurdle_cleared"], D("79343716.15"))
        self.assertEqual(points["catch_up_complete"], D("86679645.19"))


if __name__ == "__main__":
    unittest.main()
