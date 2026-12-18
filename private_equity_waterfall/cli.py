"""Command line interface.

Exit codes: 0 fine, 1 a check failed (clawback due with --fail-on-clawback),
2 bad input.
"""

from __future__ import annotations

import argparse
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path

from .model import load_fund, validate
from .report import (
    fmt_money,
    result_csv,
    result_json,
    result_markdown,
    result_text,
    sensitivity_csv,
    sensitivity_json,
    sensitivity_markdown,
    sensitivity_text,
)
from .waterfall import breakeven_proceeds, run_waterfall, sensitivity, term_variants

DEFAULT_MULTIPLES = "0.5,0.8,1.0,1.2,1.5,1.6,1.7,1.8,2.0,2.5,3.0"


def _add_format(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--format", choices=["text", "markdown", "csv", "json"], default="text"
    )
    parser.add_argument("--out", help="write to this file instead of printing")


def _emit(text: str, out: str | None) -> None:
    if out:
        Path(out).write_text(text, encoding="utf-8")
        print(f"Wrote {out}")
    else:
        sys.stdout.write(text)


def _load(path: str):
    fund = load_fund(path)
    problems = validate(fund)
    if problems:
        for problem in problems:
            print(f"error: {problem}", file=sys.stderr)
        raise SystemExit(2)
    return fund


def cmd_run(args) -> int:
    fund = _load(args.fund)
    proceeds = None
    if args.proceeds is not None:
        try:
            proceeds = Decimal(args.proceeds)
        except InvalidOperation:
            print("error: --proceeds is not a number", file=sys.stderr)
            return 2
    result = run_waterfall(fund, proceeds=proceeds)
    renderers = {
        "text": result_text,
        "markdown": result_markdown,
        "csv": result_csv,
        "json": result_json,
    }
    _emit(renderers[args.format](result), args.out)
    if args.fail_on_clawback and result.clawback_due > 0:
        return 1
    return 0


def cmd_sensitivity(args) -> int:
    fund = _load(args.fund)
    try:
        multiples = [Decimal(part.strip()) for part in args.multiples.split(",") if part.strip()]
    except InvalidOperation:
        print("error: --multiples must be numbers separated by commas", file=sys.stderr)
        return 2
    if not multiples:
        print("error: --multiples is empty", file=sys.stderr)
        return 2
    rows = sensitivity(fund, multiples)
    if args.format == "markdown":
        text = sensitivity_markdown(fund.currency, rows)
    elif args.format == "csv":
        text = sensitivity_csv(rows)
    elif args.format == "json":
        text = sensitivity_json(rows)
    else:
        text = sensitivity_text(fund.currency, rows)
    _emit(text, args.out)
    return 0


def cmd_compare(args) -> int:
    fund = _load(args.fund)
    lines = [f"Same fund, three sets of terms ({fund.currency})", "-" * 72]
    base_gp = None
    for label, variant in term_variants(fund):
        result = run_waterfall(variant)
        if base_gp is None:
            base_gp = result.gp_total
        diff = result.gp_total - base_gp
        lines.append(
            f"{label:<28} GP {result.gp_total:>18,.2f}   "
            f"LPs {result.lp_total:>18,.2f}   GP vs terms {diff:>+16,.2f}"
        )
    lines += [
        "",
        "The gap between the first two lines is what the catch-up clause "
        "is worth to the GP on this fund. The third line shows the hurdle "
        "and catch-up together.",
    ]
    _emit("\n".join(lines) + "\n", args.out)
    return 0


def cmd_breakeven(args) -> int:
    fund = _load(args.fund)
    points = breakeven_proceeds(fund)
    c = fund.currency
    lines = [
        f"Proceeds needed at each stage for {fund.name}",
        f"  Return of capital:  {fmt_money(c, points['return_of_capital'])}",
        f"  Hurdle cleared:     {fmt_money(c, points['hurdle_cleared'])}",
        f"  Catch-up complete:  {fmt_money(c, points['catch_up_complete'])}",
        "",
        "Below the hurdle line the GP earns nothing. Between the hurdle "
        "and catch-up lines every extra dollar goes mostly to the GP. "
        "Above the catch-up line the split settles at the carry rate.",
    ]
    _emit("\n".join(lines) + "\n", args.out)
    return 0


def cmd_validate(args) -> int:
    fund = load_fund(args.fund)
    problems = validate(fund)
    if problems:
        for problem in problems:
            print(f"problem: {problem}")
        return 2
    print(f"{args.fund} is valid: {fund.name}, "
          f"{len(fund.investors)} investors, terms look sane.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="private-equity-waterfall",
        description="Work out who gets what in a private equity fund waterfall.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="run the waterfall on a fund file")
    run.add_argument("fund")
    run.add_argument("--proceeds", help="override total proceeds")
    run.add_argument("--fail-on-clawback", action="store_true",
                     help="exit 1 if a clawback is due")
    _add_format(run)
    run.set_defaults(func=cmd_run)

    sens = sub.add_parser("sensitivity", help="LP and GP take at each gross multiple")
    sens.add_argument("fund")
    sens.add_argument("--multiples", default=DEFAULT_MULTIPLES)
    _add_format(sens)
    sens.set_defaults(func=cmd_sensitivity)

    compare = sub.add_parser("compare", help="price the hurdle and catch-up clauses")
    compare.add_argument("fund")
    compare.add_argument("--out")
    compare.set_defaults(func=cmd_compare)

    breakeven = sub.add_parser("breakeven", help="proceeds needed at each stage")
    breakeven.add_argument("fund")
    breakeven.add_argument("--out")
    breakeven.set_defaults(func=cmd_breakeven)

    validate_cmd = sub.add_parser("validate", help="check a fund file")
    validate_cmd.add_argument("fund")
    validate_cmd.set_defaults(func=cmd_validate)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (ValueError, FileNotFoundError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
