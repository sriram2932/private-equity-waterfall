"""Text, Markdown, CSV and JSON reports."""

from __future__ import annotations

import csv
import io
import json
from decimal import Decimal

from .waterfall import Result, SensitivityRow


def fmt_money(currency: str, value: Decimal) -> str:
    sign = "-" if value < 0 else ""
    return f"{sign}{currency} {abs(value):,.2f}"


def _pct(value) -> str:
    return "n/a" if value is None else f"{value:.2f}%"


def _verdict(result: Result) -> str:
    if result.profit <= 0:
        return "The fund lost money, so there is no carry to argue about."
    if not result.hurdle_cleared:
        return (
            "Profit did not clear the preferred return, so the GP earns "
            "no carried interest."
        )
    if result.catch_up_total > 0 and not result.catch_up_complete:
        return (
            "The hurdle cleared but proceeds ran out inside the catch-up, "
            "so the GP gets only part of the carry share."
        )
    if result.catch_up_complete:
        return (
            "The catch-up finished, so the GP ends up with the full carry "
            "share of all profit, hurdle included."
        )
    return "Profit above the hurdle was split at the carry rate."


def result_text(result: Result) -> str:
    c = result.currency
    lines = [
        f"Waterfall for {result.fund_name}",
        "=" * 60,
        f"Called capital   {fmt_money(c, result.called_capital)}",
        f"Total proceeds   {fmt_money(c, result.total_proceeds)}",
        f"Profit           {fmt_money(c, result.profit)}",
        f"Preferred return {fmt_money(c, result.pref_amount)} (hurdle amount)",
        "",
        f"{'Tier':<26}{'Total':>18}{'To LPs':>18}{'To GP':>18}",
        "-" * 80,
    ]
    for tier in result.tiers:
        lines.append(
            f"{tier.name:<26}{tier.total:>18,.2f}{tier.to_lp:>18,.2f}"
            f"{tier.to_gp:>18,.2f}"
        )
    lines += [
        "-" * 80,
        f"{'Total':<26}{result.total_proceeds:>18,.2f}"
        f"{result.lp_total:>18,.2f}{result.gp_total:>18,.2f}",
        "",
        _verdict(result),
        "",
        f"LP profit           {fmt_money(c, result.lp_profit)}",
        f"GP carried interest {fmt_money(c, result.gp_total)}",
        f"Effective carry     {_pct(result.effective_carry_pct)} of profit",
        f"Gross MOIC {result.gross_moic}x   Net MOIC {result.net_moic}x",
        f"Gross IRR {_pct(result.gross_irr_pct)} a year   "
        f"Net IRR {_pct(result.net_irr_pct)} a year",
    ]
    if result.interim_carry_paid > 0:
        lines += [
            "",
            f"Carry already paid on earlier exits: "
            f"{fmt_money(c, result.interim_carry_paid)}",
            f"Final whole-fund entitlement: {fmt_money(c, result.gp_total)}",
            f"Clawback due back to LPs: {fmt_money(c, result.clawback_due)}",
        ]
    if result.investors:
        lines += ["", "Investor shares (pro rata to contributions)", "-" * 80]
        for share in result.investors:
            lines.append(
                f"{share.name:<28} {share.share_pct:>6}%  in "
                f"{share.contribution:>16,.2f}  out "
                f"{share.distributions:>16,.2f}  profit "
                f"{share.profit:>16,.2f}"
            )
    return "\n".join(lines) + "\n"


def result_markdown(result: Result) -> str:
    c = result.currency
    lines = [
        f"# Waterfall for {result.fund_name}",
        "",
        f"Called capital {fmt_money(c, result.called_capital)}, proceeds "
        f"{fmt_money(c, result.total_proceeds)}, profit "
        f"{fmt_money(c, result.profit)}. Preferred return (hurdle amount) "
        f"{fmt_money(c, result.pref_amount)}.",
        "",
        "| Tier | Total | To LPs | To GP | Note |",
        "| --- | ---: | ---: | ---: | --- |",
    ]
    for tier in result.tiers:
        lines.append(
            f"| {tier.name} | {tier.total:,.2f} | {tier.to_lp:,.2f} | "
            f"{tier.to_gp:,.2f} | {tier.note} |"
        )
    lines += [
        f"| **Total** | **{result.total_proceeds:,.2f}** | "
        f"**{result.lp_total:,.2f}** | **{result.gp_total:,.2f}** | |",
        "",
        _verdict(result),
        "",
        f"- LP profit: {fmt_money(c, result.lp_profit)}",
        f"- GP carried interest: {fmt_money(c, result.gp_total)} "
        f"({_pct(result.effective_carry_pct)} of profit)",
        f"- Gross MOIC {result.gross_moic}x, net MOIC {result.net_moic}x",
        f"- Gross IRR {_pct(result.gross_irr_pct)} a year, net IRR "
        f"{_pct(result.net_irr_pct)} a year",
    ]
    if result.interim_carry_paid > 0:
        lines.append(
            f"- Clawback: {fmt_money(c, result.interim_carry_paid)} was paid "
            f"early against a final entitlement of "
            f"{fmt_money(c, result.gp_total)}, so "
            f"{fmt_money(c, result.clawback_due)} is due back to LPs."
        )
    if result.investors:
        lines += [
            "",
            "## Investor shares",
            "",
            "| Investor | Share | Contribution | Distributions | Profit | MOIC |",
            "| --- | ---: | ---: | ---: | ---: | ---: |",
        ]
        for share in result.investors:
            lines.append(
                f"| {share.name} | {share.share_pct}% | "
                f"{share.contribution:,.2f} | {share.distributions:,.2f} | "
                f"{share.profit:,.2f} | {share.moic}x |"
            )
    return "\n".join(lines) + "\n"


def result_csv(result: Result) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["tier", "total", "to_lp", "to_gp", "note"])
    for tier in result.tiers:
        writer.writerow([tier.name, tier.total, tier.to_lp, tier.to_gp, tier.note])
    writer.writerow(["Total", result.total_proceeds, result.lp_total, result.gp_total, ""])
    return buffer.getvalue()


def result_dict(result: Result) -> dict:
    def num(value):
        return None if value is None else float(value)

    return {
        "fund": result.fund_name,
        "currency": result.currency,
        "called_capital": num(result.called_capital),
        "total_proceeds": num(result.total_proceeds),
        "profit": num(result.profit),
        "preferred_return": num(result.pref_amount),
        "tiers": [
            {
                "name": t.name,
                "total": num(t.total),
                "to_lp": num(t.to_lp),
                "to_gp": num(t.to_gp),
                "note": t.note,
            }
            for t in result.tiers
        ],
        "lp_total": num(result.lp_total),
        "gp_total": num(result.gp_total),
        "lp_profit": num(result.lp_profit),
        "effective_carry_pct": num(result.effective_carry_pct),
        "gross_moic": num(result.gross_moic),
        "net_moic": num(result.net_moic),
        "gross_irr_pct": result.gross_irr_pct,
        "net_irr_pct": result.net_irr_pct,
        "hurdle_cleared": result.hurdle_cleared,
        "catch_up_complete": result.catch_up_complete,
        "interim_carry_paid": num(result.interim_carry_paid),
        "clawback_due": num(result.clawback_due),
        "investors": [
            {
                "name": s.name,
                "share_pct": num(s.share_pct),
                "contribution": num(s.contribution),
                "distributions": num(s.distributions),
                "profit": num(s.profit),
                "moic": num(s.moic),
            }
            for s in result.investors
        ],
    }


def result_json(result: Result) -> str:
    return json.dumps(result_dict(result), indent=2) + "\n"


def sensitivity_text(currency: str, rows: list[SensitivityRow]) -> str:
    lines = [
        f"{'Gross MOIC':>10}{'Proceeds':>20}{'To LPs':>20}{'To GP':>20}"
        f"{'Eff. carry':>12}{'Net MOIC':>10}",
        "-" * 92,
    ]
    for row in rows:
        lines.append(
            f"{row.multiple:>9}x{row.proceeds:>20,.2f}{row.lp_total:>20,.2f}"
            f"{row.gp_total:>20,.2f}{_pct(row.effective_carry_pct):>12}"
            f"{row.net_moic:>9}x"
        )
    lines.append(f"All amounts in {currency}.")
    return "\n".join(lines) + "\n"


def sensitivity_markdown(currency: str, rows: list[SensitivityRow]) -> str:
    lines = [
        f"All amounts in {currency}.",
        "",
        "| Gross MOIC | Proceeds | To LPs | To GP | Effective carry | Net MOIC |",
        "| ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for row in rows:
        lines.append(
            f"| {row.multiple}x | {row.proceeds:,.2f} | {row.lp_total:,.2f} | "
            f"{row.gp_total:,.2f} | {_pct(row.effective_carry_pct)} | "
            f"{row.net_moic}x |"
        )
    return "\n".join(lines) + "\n"


def sensitivity_csv(rows: list[SensitivityRow]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        ["gross_moic", "proceeds", "to_lp", "to_gp", "effective_carry_pct", "net_moic"]
    )
    for row in rows:
        writer.writerow([
            row.multiple, row.proceeds, row.lp_total, row.gp_total,
            "" if row.effective_carry_pct is None else row.effective_carry_pct,
            row.net_moic,
        ])
    return buffer.getvalue()


def sensitivity_json(rows: list[SensitivityRow]) -> str:
    return json.dumps(
        [
            {
                "gross_moic": float(r.multiple),
                "proceeds": float(r.proceeds),
                "to_lp": float(r.lp_total),
                "to_gp": float(r.gp_total),
                "effective_carry_pct": (
                    None if r.effective_carry_pct is None
                    else float(r.effective_carry_pct)
                ),
                "net_moic": float(r.net_moic),
            }
            for r in rows
        ],
        indent=2,
    ) + "\n"
