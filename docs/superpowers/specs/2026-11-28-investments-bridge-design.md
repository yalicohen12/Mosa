# Count non-traded investments in the equity bridge

Status: draft, awaiting approval. Branch from `dev`.

## Why
The bridge adds cash, securities and `EquityMethodInvestments` only. At 2026-09-30 AMZN also files
$143.7B of `EquitySecuritiesWithoutReadilyDeterminableFairValueAmount` and $146.2B of
`AvailableForSaleSecuritiesDebtSecurities` held apart from its short-term securities. Neither is counted,
while all debt is deducted. The gap is about $21 a share after tax.

## Goals
Count holdings that are provably not already counted. Non-goals: margin and capex defaults, long-term
investment totals, bank/insurer (residual income) valuations. Anti-goal: any double counting.

## Approaches
1. **Overlap guards on the tags (picked).** Corrected below after a dry run on the cached filings.
2. Warn only. No double-count risk, default stays wrong.
3. Parse each filing's dimensional XBRL. Most accurate, much more work.

The two guards first proposed under approach 1 are dropped:
- "Use the long-term investments total" adds assets that are offset by liabilities the bridge ignores
  (utility decommissioning trusts, insurance run-off assets at GE and CVS).
- "Add debt securities when larger than cash plus short-term securities" double counts NFLX ($8.2B of
  securities that match its $8.2B of cash). A stricter version (also fits in other noncurrent assets)
  still does.

## Design
- **Non-traded equity:** add the `EquitySecuritiesWithoutReadilyDeterminableFairValueAmount` value to the
  equity-method stakes. The two are separate by accounting definition, so no overlap guard is needed.
- **Debt securities:** no general rule. A hand-checked list in `app/data/overrides.py`, starting with AMZN,
  names the companies whose debt-securities tag is outside cash and short-term securities. Everyone else is
  unchanged.
- **Tax:** the newly added amounts count at carrying value x (1 - 0.21). Equity-method stakes stay at book.
  0.21 is an assumption: cost basis is not used.
- **Labels:** bridge card, provenance tree, Excel export and the Methodology page say "investments and
  equity-method stakes" and show the tax haircut. Provenance and the Excel formulas must still reconcile.
- **Cache:** bump `NORMALIZER_VERSION`.

## Expected effect
AMZN: about +$21 a share (about +$10.4 equity, +$10.6 debt securities). Value also rises for other
non-traded equity holders, among them GOOGL, NVDA, META, INTC, MSFT, UBER and CSCO. ROIC rises slightly for
them, because the same field is removed from invested capital.

## Tests
Normalizer: the new tag is read. Bridge: eqm + 0.79 x non-traded equity; the listed company also gets its
debt securities; an unlisted company with the same tag (NFLX shape) does not.

## Left to the builder
Field names, and whether the tax haircut is applied in `inputs.py` or shown as its own bridge line.

## Follow-ups (not in scope)
NVDA appears to show cash only, with no short-term securities: check for an unmapped tag.
