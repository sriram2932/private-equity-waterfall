"""The waterfall itself.

This is a European, whole-fund waterfall. Every dollar of proceeds is
paid out in a fixed order:

1. Return of capital: investors (the LPs) get their money back.
2. Preferred return: LPs get profit up to the hurdle rate.
3. GP catch-up: the manager (the GP) takes a large share until the GP
   holds the carry percentage of all profit paid out so far.
4. Carried interest split: what is left is split, usually 80/20.

The one number people get wrong is the catch-up. With an 8 percent
hurdle, 20 percent carry and a full catch-up, the GP does not end up
with 20 percent of the profit above the hurdle. Once the catch-up
finishes, the GP holds 20 percent of all the profit, hurdle included.
The worked example in the README shows this with real numbers.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from decimal import ROUND_HALF_UP, Decimal

from .model import Fund, Terms, validate

CENT = Decimal("0.01")


def money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


@dataclass
class Tier:
    name: str
    total: Decimal
    to_lp: Decimal
    to_gp: Decimal
    note: str


@dataclass
class InvestorShare:
    name: str
    contribution: Decimal
    share_pct: Decimal
    distributions: Decimal
    profit: Decimal
    moic: Decimal


@dataclass
class Result:
    fund_name: str
    currency: str
    called_capital: Decimal
    total_proceeds: Decimal
    profit: Decimal
    pref_amount: Decimal
    catch_up_total: Decimal
    catch_up_target_gp: Decimal
    tiers: list[Tier]
    lp_total: Decimal
    gp_total: Decimal
    lp_profit: Decimal
    effective_carry_pct: Decimal | None
    gross_moic: Decimal
    net_moic: Decimal
    gross_irr_pct: float | None
    net_irr_pct: float | None
    hurdle_cleared: bool
    catch_up_complete: bool
    investors: list[InvestorShare]
    interim_carry_paid: Decimal
    clawback_due: Decimal


def preferred_return(capital: Decimal, terms: Terms, years: float) -> Decimal:
    """Profit the LPs must see before the GP earns any carry."""
    if terms.hurdle_rate == 0:
        return Decimal("0.00")
    if terms.pref_compounding == "simple":
        return money(capital * terms.hurdle_rate * Decimal(str(years)))
    growth = (1.0 + float(terms.hurdle_rate)) ** years - 1.0
    return money(capital * Decimal(str(growth)))


def catch_up_size(pref: Decimal, terms: Terms) -> tuple[Decimal, Decimal]:
    """Return (total catch-up tier size, GP share of it) for a full catch-up.

    The tier ends when the GP holds carry_rate of all profit paid so far,
    that is pref plus the catch-up tier itself. If the GP takes a share
    c of the tier and the tier is T, then c*T = carry*(pref + T), so
    T = carry*pref / (c - carry). At c = 1 and carry = 0.20 this is the
    familiar quarter of the pref.
    """
    if terms.catch_up_rate == 0 or terms.carry_rate == 0 or pref <= 0:
        return Decimal("0.00"), Decimal("0.00")
    total = terms.carry_rate * pref / (terms.catch_up_rate - terms.carry_rate)
    total = money(total)
    return total, money(total * terms.catch_up_rate)


def _irr_pct(moic: Decimal, years: float) -> float | None:
    if moic <= 0 or years <= 0:
        return None
    return (float(moic) ** (1.0 / years) - 1.0) * 100.0


def run_waterfall(fund: Fund, proceeds: Decimal | None = None) -> Result:
    problems = validate(fund)
    if problems:
        raise ValueError("; ".join(problems))
    terms = fund.terms
    total_proceeds = money(fund.total_proceeds if proceeds is None else proceeds)
    if total_proceeds < 0:
        raise ValueError("proceeds cannot be negative")
    capital = money(fund.called_capital)
    pref = preferred_return(capital, terms, fund.holding_years)
    catch_total, catch_gp_target = catch_up_size(pref, terms)

    remaining = total_proceeds
    tiers: list[Tier] = []

    def take(amount: Decimal) -> Decimal:
        nonlocal remaining
        paid = min(remaining, max(amount, Decimal("0")))
        remaining -= paid
        return paid

    roc = take(capital)
    tiers.append(Tier(
        "Return of capital", roc, roc, Decimal("0.00"),
        "LPs get their called capital back first."
        if roc == capital else "Proceeds did not cover called capital.",
    ))

    pref_paid = take(pref)
    tiers.append(Tier(
        "Preferred return", pref_paid, pref_paid, Decimal("0.00"),
        f"Hurdle {terms.hurdle_rate * 100}% a year for "
        f"{fund.holding_years:g} years, {terms.pref_compounding}.",
    ))

    catch_paid = take(catch_total)
    catch_gp = money(catch_paid * terms.catch_up_rate)
    catch_lp = catch_paid - catch_gp
    if catch_total == 0:
        catch_note = "No catch-up tier in these terms."
    elif catch_paid == catch_total:
        catch_note = "GP now holds the carry share of all profit so far."
    else:
        catch_note = "Proceeds ran out part way through the catch-up."
    tiers.append(Tier("GP catch-up", catch_paid, catch_lp, catch_gp, catch_note))

    split_total = take(remaining)
    split_gp = money(split_total * terms.carry_rate)
    split_lp = split_total - split_gp
    tiers.append(Tier(
        "Carried interest split", split_total, split_lp, split_gp,
        f"Remainder split {(1 - terms.carry_rate) * 100:g}/"
        f"{terms.carry_rate * 100:g} LP/GP.",
    ))

    lp_total = sum((t.to_lp for t in tiers), Decimal("0"))
    gp_total = sum((t.to_gp for t in tiers), Decimal("0"))
    profit = total_proceeds - capital
    lp_profit = lp_total - capital
    effective = None
    if profit > 0:
        effective = (gp_total / profit * 100).quantize(Decimal("0.01"))
    gross_moic = (total_proceeds / capital).quantize(Decimal("0.0001"))
    net_moic = (lp_total / capital).quantize(Decimal("0.0001"))

    investors = _allocate(fund, lp_total)
    clawback = max(Decimal("0.00"), money(fund.interim_carry_paid - gp_total))

    return Result(
        fund_name=fund.name,
        currency=fund.currency,
        called_capital=capital,
        total_proceeds=total_proceeds,
        profit=profit,
        pref_amount=pref,
        catch_up_total=catch_total,
        catch_up_target_gp=catch_gp_target,
        tiers=tiers,
        lp_total=lp_total,
        gp_total=gp_total,
        lp_profit=lp_profit,
        effective_carry_pct=effective,
        gross_moic=gross_moic,
        net_moic=net_moic,
        gross_irr_pct=_irr_pct(gross_moic, fund.holding_years),
        net_irr_pct=_irr_pct(net_moic, fund.holding_years),
        hurdle_cleared=pref_paid == pref and profit > pref,
        catch_up_complete=catch_total > 0 and catch_paid == catch_total,
        investors=investors,
        interim_carry_paid=money(fund.interim_carry_paid),
        clawback_due=clawback,
    )


def _allocate(fund: Fund, lp_total: Decimal) -> list[InvestorShare]:
    """Split LP distributions pro rata. Rounding residue goes to the
    largest investor so the shares add back to the LP total exactly."""
    if not fund.investors:
        return []
    capital = fund.called_capital
    shares: list[InvestorShare] = []
    for investor in fund.investors:
        share = investor.contribution / capital
        dist = money(lp_total * share)
        shares.append(InvestorShare(
            name=investor.name,
            contribution=money(investor.contribution),
            share_pct=(share * 100).quantize(Decimal("0.01")),
            distributions=dist,
            profit=dist - money(investor.contribution),
            moic=(dist / investor.contribution).quantize(Decimal("0.0001")),
        ))
    residue = lp_total - sum((s.distributions for s in shares), Decimal("0"))
    if residue != 0:
        biggest = max(shares, key=lambda s: s.contribution)
        biggest.distributions += residue
        biggest.profit += residue
        biggest.moic = (biggest.distributions / biggest.contribution).quantize(
            Decimal("0.0001")
        )
    return shares


@dataclass
class SensitivityRow:
    multiple: Decimal
    proceeds: Decimal
    lp_total: Decimal
    gp_total: Decimal
    effective_carry_pct: Decimal | None
    net_moic: Decimal


def sensitivity(fund: Fund, multiples: list[Decimal]) -> list[SensitivityRow]:
    rows = []
    for multiple in multiples:
        if multiple < 0:
            raise ValueError("multiples cannot be negative")
        proceeds = money(fund.called_capital * multiple)
        result = run_waterfall(fund, proceeds=proceeds)
        rows.append(SensitivityRow(
            multiple=multiple,
            proceeds=proceeds,
            lp_total=result.lp_total,
            gp_total=result.gp_total,
            effective_carry_pct=result.effective_carry_pct,
            net_moic=result.net_moic,
        ))
    return rows


def term_variants(fund: Fund) -> list[tuple[str, Fund]]:
    """The same fund under three sets of terms, to price each clause."""
    no_catch = replace(fund, terms=replace(fund.terms, catch_up_rate=Decimal("0")))
    no_hurdle = replace(
        fund,
        terms=replace(
            fund.terms, hurdle_rate=Decimal("0"), catch_up_rate=Decimal("0")
        ),
    )
    return [
        ("Terms as written", fund),
        ("No catch-up", no_catch),
        ("No hurdle, no catch-up", no_hurdle),
    ]


def breakeven_proceeds(fund: Fund) -> dict[str, Decimal]:
    """Proceeds needed to clear the hurdle and to finish the catch-up."""
    pref = preferred_return(fund.called_capital, fund.terms, fund.holding_years)
    catch_total, _ = catch_up_size(pref, fund.terms)
    return {
        "return_of_capital": money(fund.called_capital),
        "hurdle_cleared": money(fund.called_capital + pref),
        "catch_up_complete": money(fund.called_capital + pref + catch_total),
    }
