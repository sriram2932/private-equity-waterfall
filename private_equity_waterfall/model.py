"""Data model and validation for a sample private equity fund.

Money is held in Decimal so the tiers add up to the cent. Rates are
Decimals too: 0.08 means 8 percent.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path


def dec(value, field_name: str) -> Decimal:
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"{field_name} is not a number: {value!r}") from exc


@dataclass
class Investor:
    name: str
    contribution: Decimal


@dataclass
class Terms:
    hurdle_rate: Decimal = Decimal("0.08")
    carry_rate: Decimal = Decimal("0.20")
    # Share of each catch-up dollar that goes to the GP. 1 means the GP
    # takes all of it until caught up. 0 means there is no catch-up tier.
    catch_up_rate: Decimal = Decimal("1")
    pref_compounding: str = "compound"  # or "simple"


@dataclass
class Fund:
    name: str
    currency: str
    called_capital: Decimal
    total_proceeds: Decimal
    holding_years: float
    terms: Terms = field(default_factory=Terms)
    investors: list[Investor] = field(default_factory=list)
    # Carry already paid to the GP on earlier exits, if any. Used only
    # for the clawback check against the final whole-fund entitlement.
    interim_carry_paid: Decimal = Decimal("0")
    note: str = ""


def fund_from_dict(data: dict) -> Fund:
    if not isinstance(data, dict):
        raise ValueError("fund file must contain a JSON object")
    terms_data = data.get("terms", {}) or {}
    terms = Terms(
        hurdle_rate=dec(terms_data.get("hurdle_rate", "0.08"), "hurdle_rate"),
        carry_rate=dec(terms_data.get("carry_rate", "0.20"), "carry_rate"),
        catch_up_rate=dec(terms_data.get("catch_up_rate", "1"), "catch_up_rate"),
        pref_compounding=str(terms_data.get("pref_compounding", "compound")).lower(),
    )
    investors = []
    for row in data.get("investors", []) or []:
        investors.append(
            Investor(
                name=str(row.get("name", "")).strip(),
                contribution=dec(row.get("contribution", 0), "contribution"),
            )
        )
    try:
        years = float(data.get("holding_years", 0))
    except (TypeError, ValueError) as exc:
        raise ValueError("holding_years is not a number") from exc
    return Fund(
        name=str(data.get("name", "")).strip(),
        currency=str(data.get("currency", "SGD")).strip() or "SGD",
        called_capital=dec(data.get("called_capital", 0), "called_capital"),
        total_proceeds=dec(data.get("total_proceeds", 0), "total_proceeds"),
        holding_years=years,
        terms=terms,
        investors=investors,
        interim_carry_paid=dec(data.get("interim_carry_paid", 0), "interim_carry_paid"),
        note=str(data.get("note", "")).strip(),
    )


def load_fund(path: str | Path) -> Fund:
    text = Path(path).read_text(encoding="utf-8")
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"{path} is not valid JSON: {exc}") from exc
    return fund_from_dict(data)


def validate(fund: Fund) -> list[str]:
    """Return a list of problems. An empty list means the fund is usable."""
    problems: list[str] = []
    if not fund.name:
        problems.append("name is empty")
    if fund.called_capital <= 0:
        problems.append("called_capital must be more than zero")
    if fund.total_proceeds < 0:
        problems.append("total_proceeds cannot be negative")
    if fund.holding_years <= 0:
        problems.append("holding_years must be more than zero")
    if fund.interim_carry_paid < 0:
        problems.append("interim_carry_paid cannot be negative")

    terms = fund.terms
    if not (Decimal("0") <= terms.hurdle_rate < Decimal("1")):
        problems.append("hurdle_rate must be from 0 up to but not including 1")
    if not (Decimal("0") <= terms.carry_rate < Decimal("1")):
        problems.append("carry_rate must be from 0 up to but not including 1")
    if not (Decimal("0") <= terms.catch_up_rate <= Decimal("1")):
        problems.append("catch_up_rate must be from 0 to 1")
    elif Decimal("0") < terms.catch_up_rate <= terms.carry_rate:
        problems.append(
            "catch_up_rate must be 0 (no catch-up) or more than carry_rate, "
            "otherwise the GP can never catch up"
        )
    if terms.pref_compounding not in ("compound", "simple"):
        problems.append("pref_compounding must be compound or simple")

    if fund.investors:
        names = [i.name for i in fund.investors]
        if any(not n for n in names):
            problems.append("every investor needs a name")
        if len(set(names)) != len(names):
            problems.append("investor names must be unique")
        if any(i.contribution <= 0 for i in fund.investors):
            problems.append("every investor contribution must be more than zero")
        total = sum((i.contribution for i in fund.investors), Decimal("0"))
        if abs(total - fund.called_capital) > Decimal("0.01"):
            problems.append(
                f"investor contributions add to {total}, not called_capital "
                f"{fund.called_capital}"
            )
    return problems
