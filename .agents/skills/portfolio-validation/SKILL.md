---
name: portfolio-validation
description: Check Kite Lens holdings normalisation, portfolio calculations and snapshot dates when implementing metrics or investigating mismatched totals.
---

# Validate portfolio figures

Read the [CLI contract and calculation rules](../../../plan.md#verified-kite-cli-contract). Trace the affected value from synthetic CLI JSON through normalisation, analytics and any saved or rendered result.

Start with two regular shares bought at ₹100 and priced at ₹120, plus 1.5 unrelated mutual fund units bought at ₹40 with NAV ₹44 and a reported pnl of zero. Expect ₹260 cost, ₹306 value and ₹46 unrealised gain, including ₹6 from the fund. Use 46 / 260 for return and 240 / 306 for the listed weight. Round only for display.

Choose relevant variations for the change.

- Vary T1, collateral and MTF separately. Check excluded quantities and disclosure. Try pledged units, repeated folios and a listed ISIN matching an MF symbol to catch double counting.
- Remove a price, set cost to zero or flag a discrepancy. Check coverage, matched rows and undefined ratios. Distinguish missing data from a genuine zero.
- Save observations on either side of IST midnight and repeat one day. Check day grouping and gaps. For candles, test fewer than two usable closes.

Check that a matching fund with zero units leaves the listed holding intact. With a positive fund quantity, count the fund only and verify the duplicate warning.

For Review, net folios before classifying winners and losers. Check that impact in percentage points sums to the open return before display rounding. Keep the matched denominator fixed across filters. For holdings value change, anchor the window to the latest saved IST day, include its cutoff, and use the earliest earlier snapshot within it. Check short and empty windows. Compare two fully priced saved days and reconcile price and quantity effects to the change in balance, including additions and removals. Suppress this comparison if either day lacks prices.

For Deep dive, verify the listed subtotal excludes funds. Exercise the instrument cache across accounts and IST dates. Test maximum drawdown against a peak that occurred before its trough.

For portfolio intelligence, remove cost and gain together in the dependency comparison. Test tied gains at the 80% cutoff, losses above gross gains, no winners and denominators of zero. Combine folios before squaring exposure weights.

For Risk, verify the same adjacent date pairs feed every estimate. Exclude today's candle and require 20 common returns. Compare correlations, downside deviation, volatility contributions and diversification benefit with an independent synthetic oracle. Check missing prices, constant series, exact offsets, unstable contributions and the displayed coverage.

Add focused pytest cases using temporary storage. Report the smallest failing input, expected and actual figures, and the first layer where they diverge.
