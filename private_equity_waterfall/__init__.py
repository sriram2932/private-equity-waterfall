"""Private equity waterfall calculator.

Return of capital, preferred return, GP catch-up and carried interest,
worked out in Decimal money with a sensitivity table and a clawback
check. Sample data only. Not financial advice.
"""

from .model import Fund, Investor, Terms, load_fund, validate
from .waterfall import Result, breakeven_proceeds, run_waterfall, sensitivity

__all__ = [
    "Fund",
    "Investor",
    "Result",
    "Terms",
    "breakeven_proceeds",
    "load_fund",
    "run_waterfall",
    "sensitivity",
    "validate",
]
