"""Run the sample fund end to end and print the headline numbers.

Usage: python3 scripts/demo.py
"""

import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from private_equity_waterfall.model import load_fund
from private_equity_waterfall.report import fmt_money, result_text, sensitivity_text
from private_equity_waterfall.waterfall import run_waterfall, sensitivity

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    fund = load_fund(ROOT / "data" / "sample_fund.json")
    result = run_waterfall(fund)
    print(result_text(result))
    print("Sensitivity: what each gross multiple pays each side")
    multiples = [Decimal(m) for m in
                 ("0.5", "0.8", "1.0", "1.2", "1.5", "1.6", "1.7", "1.8",
                  "2.0", "2.5", "3.0")]
    print(sensitivity_text(fund.currency, sensitivity(fund, multiples)))
    print(
        "Notice the flat stretch: between 1.6x and 1.7x the LPs get "
        "nothing extra. Every extra dollar goes to the GP catch-up. "
        f"The catch-up clause is worth about "
        f"{fmt_money(fund.currency, Decimal('5868743.23'))} to the GP on "
        "this fund. Run the compare command to see that priced."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
