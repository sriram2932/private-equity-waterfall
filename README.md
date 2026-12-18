# Private Equity Waterfall

I built this to understand one clause properly: the GP catch-up.

A private equity fund does not just split profit 80/20. The money comes
out in a fixed order, called the waterfall. Investors (LPs) get their
capital back first. Then they get a preferred return up to a hurdle
rate, usually 8 percent a year. Then the manager (the GP) catches up,
taking most or all of the next chunk until the GP holds 20 percent of
all the profit paid out so far. Only after that does the 80/20 split
start.

That catch-up is the part people get wrong. It sounds like the GP only
earns 20 percent of the profit above the hurdle. With a full catch-up,
that is not true. Once the catch-up finishes, the GP holds 20 percent
of all the profit, hurdle included. This tool works the numbers so you
can see it happen, tier by tier, and price what each clause is worth.

Standard library only. Money is Decimal, so the tiers add up to the
cent. 52 tests.

## The sample fund

`data/sample_fund.json` is a made up fund. SGD 50 million called,
SGD 90 million of proceeds over 6 years, 8 percent hurdle compounded,
20 percent carry, full catch-up, four sample investors.

| Tier | Total | To LPs | To GP |
| --- | ---: | ---: | ---: |
| Return of capital | 50,000,000.00 | 50,000,000.00 | 0.00 |
| Preferred return | 29,343,716.15 | 29,343,716.15 | 0.00 |
| GP catch-up | 7,335,929.04 | 0.00 | 7,335,929.04 |
| Carried interest split | 3,320,354.81 | 2,656,283.85 | 664,070.96 |
| **Total** | **90,000,000.00** | **82,000,000.00** | **8,000,000.00** |

Profit is SGD 40 million and the GP gets exactly SGD 8 million, which
is 20 percent of all of it. The hurdle did not reduce the GP share at
all. It only decided when the GP starts getting paid.

Gross MOIC is 1.80x and net MOIC for LPs is 1.64x. Gross IRR works out
to 10.29 percent a year, net 8.59 percent. The sample also sets
SGD 8.5 million of carry paid on earlier exits, so the clawback check
shows SGD 500,000 due back to LPs against the final entitlement.

## What the clauses are worth

The `compare` command runs the same fund under three sets of terms:

- Terms as written: GP gets SGD 8,000,000.00.
- No catch-up: GP gets SGD 2,131,256.77. The catch-up clause alone is
  worth SGD 5,868,743.23 to the GP on this fund.
- No hurdle and no catch-up: GP gets SGD 8,000,000.00 again, exactly
  the same as the terms as written. Once a full catch-up completes,
  the hurdle changes timing, not the final split.

The sensitivity table shows the other side of it. At 1.5x gross the GP
gets nothing, because profit has not cleared the hurdle. At 1.6x the
GP gets SGD 656,283.85, which is 2.19 percent of profit. Between 1.6x
and 1.7x the LPs get nothing extra at all. Every extra dollar goes
into the catch-up. From 1.8x up, the GP share settles at exactly
20 percent of profit and stays there.

The `breakeven` command gives the proceeds needed at each stage:
SGD 50,000,000 to return capital, SGD 79,343,716.15 to clear the
hurdle, SGD 86,679,645.19 to finish the catch-up.

## How to run it

```bash
python3 scripts/demo.py
python3 -m private_equity_waterfall run data/sample_fund.json
python3 -m private_equity_waterfall run data/sample_fund.json --format markdown
python3 -m private_equity_waterfall run data/sample_fund.json --proceeds 65000000
python3 -m private_equity_waterfall sensitivity data/sample_fund.json
python3 -m private_equity_waterfall compare data/sample_fund.json
python3 -m private_equity_waterfall breakeven data/sample_fund.json
python3 -m private_equity_waterfall validate data/sample_fund.json
```

Formats are text, markdown, csv and json where they make sense. Add
`--out file` to write to a file instead of printing. Exit codes: 0 is
fine, 1 means a clawback is due when you pass `--fail-on-clawback`,
2 means bad input.

Run the tests with:

```bash
python3 -m unittest discover -s tests
```

## Your own fund file

Copy `data/sample_fund.json` and change the numbers. The fields:

- `called_capital` and `total_proceeds`: money in, money out.
- `holding_years`: used for the hurdle amount and the IRR figures.
- `terms.hurdle_rate`: 0.08 means 8 percent a year.
- `terms.carry_rate`: 0.2 means the GP takes 20 percent.
- `terms.catch_up_rate`: the GP share of each catch-up dollar. 1 is a
  full catch-up, 0.8 is a partial one, 0 removes the tier.
- `terms.pref_compounding`: `compound` or `simple`.
- `investors`: contributions must add up to called capital. LP
  distributions are split pro rata.
- `interim_carry_paid`: optional. Carry already paid on early exits,
  used only for the clawback check.

The catch-up maths, for the record: the tier ends when the GP holds
the carry share of pref plus the tier itself. If the GP takes a share
c of a tier of size T, then c times T equals carry times (pref + T),
so T = carry x pref / (c - carry). At c = 1 and carry = 0.20 that is
the familiar quarter of the pref.

## Honest scope

This is a learning model with simplified assumptions. Sample data
only, no live market data, no financial advice.

- It is a European whole-fund waterfall. It does not do deal-by-deal
  American waterfalls, where carry is paid exit by exit. The clawback
  check is the bridge between the two: interim carry paid against the
  final whole-fund entitlement.
- One capital call, one proceeds figure, one holding period. Real
  funds call and return money over years, so a real hurdle accrues on
  each cash flow with its own dates. The IRR here is the simple
  multiple-to-annual-rate conversion, not an XIRR on dated cash flows.
- No management fees, fund expenses, GP commitment, fee offsets,
  taxes or escrow. All of those move the real numbers.
- Every investor gets the same MOIC because distributions are pro
  rata. Side letters would change that.

I come from quantity surveying and project cost work, where who gets
paid in what order, and what a clause is worth in dollars, is the whole
job. A waterfall is the same discipline in a different industry, which
is why I wanted to build it properly instead of just reading about it.

## Licence

MIT. See LICENSE.
