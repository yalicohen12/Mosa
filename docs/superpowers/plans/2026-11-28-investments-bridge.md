# Non-traded Investments in the Equity Bridge Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Count non-traded investments in the EV-to-equity bridge without double counting.

**Architecture:** A new balance-sheet field `other_investments` holds the carrying value. `base_from_fundamentals` adds it, after tax, to the existing `equity_investments` base input, so the DCF, bridge schema and Excel formulas keep their shape.

**Tech Stack:** Python (pydantic, pytest via `uv`), React/TypeScript for two labels.

**Spec:** `docs/superpowers/specs/2026-11-28-investments-bridge-design.md`

## Global Constraints
- Branch from `dev`, not from the current `feat/value-backtest` checkout. Copy this plan and the spec onto the branch.
- Non-traded equity tag: `EquitySecuritiesWithoutReadilyDeterminableFairValueAmount`, every company.
- Debt-securities tag `AvailableForSaleSecuritiesDebtSecurities`: only tickers listed in `app/data/overrides.py`, starting with `AMZN`.
- Added amounts count at carrying value x (1 - 0.21). Equity-method stakes stay at book.
- No new dependencies. No merge or push without being asked.

## Review Focus
- Listed ticker with no debt-securities fact in a period: field is the equity amount alone, no error.
- Neither tag filed: `other_investments` is `None` and the value is unchanged.
- Latest 10-Q omits the tag: the latest 10-K figure is used (existing `latest()` fallback).
- Lower-case ticker: the list still matches.
- Provenance: bridge value still equals the sum of its children with their signs.

---

### Task 1: Read the holdings and add them after tax

**Files:**
- Modify: `app/data/overrides.py`, `app/data/normalize.py` (`INST`, `BAL_SOURCES`, `_Ctx`, `balance`, `normalize`), `app/engine/fundamentals.py` (`BalanceSheet`), `app/engine/inputs.py`, `app/engine/roic.py:71`, `app/config.py` (`NORMALIZER_VERSION` + 1, with a short note in its comment)
- Test: `tests/data/test_normalize.py`

**Interfaces:**
- Produces: `overrides.DEBT_SECURITIES_OUTSIDE_CASH: set[str] = {"AMZN"}`; `BalanceSheet.other_investments: float | None` (carrying value, USD); `inputs.OTHER_INVESTMENT_TAX = 0.21`; `BAL_SOURCES["other_investments"] = ("equity_nonmarketable", "debt_sec_outside")`

- [ ] **Step 1: Write the failing tests**

```python
HOLDINGS = [INST("EquityMethodInvestments", [("2024-12-31", 400)]),
            INST("EquitySecuritiesWithoutReadilyDeterminableFairValueAmount", [("2024-12-31", 1000)]),
            INST("AvailableForSaleSecuritiesDebtSecurities", [("2024-12-31", 2000)])]


@pytest.mark.parametrize("ticker,other", [("T", 1000), ("AMZN", 3000), ("amzn", 3000)])
def test_other_investments_added_after_tax(ticker, other):
    from app.engine.inputs import base_from_fundamentals
    f = normalize(mk(HOLDINGS), ticker=ticker, cik=1, today=date(2025, 6, 1))
    assert f.annual[-1].balance.other_investments == other
    assert f.annual[-1].balance.equity_investments == 400
    base = base_from_fundamentals(f.model_copy(update={"shares_outstanding": 1e6}), 10.0)
    assert base.equity_investments == pytest.approx((400 + 0.79 * other) / 1e6)


def test_other_investments_absent_or_equity_only():
    f = normalize(mk(), ticker="AMZN", cik=1, today=date(2025, 6, 1))
    assert f.annual[-1].balance.other_investments is None
    g = normalize(mk(HOLDINGS[:2]), ticker="AMZN", cik=1, today=date(2025, 6, 1))
    assert g.annual[-1].balance.other_investments == 1000
```

- [ ] **Step 2: Run** `uv run python -m pytest tests/data/test_normalize.py -q`. Expected: the new tests FAIL (`other_investments` unknown).
- [ ] **Step 3: Implement.** `normalize()` sets a flag on `_Ctx` from `ticker.upper()`; `balance()` reads the debt tag only when it is set. In `invested_capital`, subtract `other_investments` (carrying value) next to `equity_investments`.
- [ ] **Step 4: Run** the same command. Expected: PASS.
- [ ] **Step 5: Commit** `fix: count non-traded investments in the equity bridge`

### Task 2: Provenance, labels and docs

**Files:**
- Modify: `app/services/provenance.py:112-116`, `app/export/xlsx.py:107,212`, `app/engine/schemas.py:160` (comment), `web/src/components/Results.tsx:51`, `web/src/pages/MethodologyPage.tsx:41`, `docs/models/dcf-fcff.md:19-22`, `docs/data/tag-mapping.md`
- Test: `tests/test_provenance.py`

**Interfaces:**
- Consumes: Task 1 field and constant.
- Produces: provenance node `stakes` ("Investments and equity-method stakes (added)"), children `equity_inv` (book) and `other_inv` (after tax), where `other_inv` has one child `other_inv_carrying` with the filing source. Zero parts are omitted.

- [ ] **Step 1: Write the failing test**

```python
def test_other_investments_reconcile_in_the_bridge(fund, served):
    for p in (fund.ttm, fund.annual[-1]):
        p.balance.equity_investments, p.balance.other_investments = 4e6, 100e6
    fund.ttm.sources["equity_investments"] = src("EquityMethodInvestments")
    fund.ttm.sources["other_investments"] = src("EquitySecuritiesWithoutReadilyDeterminableFairValueAmount")
    n = {x["id"]: x for x in client.get("/api/companies/T/provenance").json()["nodes"]}
    assert n["other_inv_carrying"]["value"] == pytest.approx(100)
    assert n["other_inv"]["value"] == pytest.approx(79)
    assert n["stakes"]["value"] == pytest.approx(83)
    assert n["bridge"]["value"] == pytest.approx(n["cash"]["value"] - n["debt"]["value"] - n["leases"]["value"] + n["stakes"]["value"])
```

- [ ] **Step 2: Run** `uv run python -m pytest tests/test_provenance.py -q`. Expected: FAIL (`KeyError: 'other_inv_carrying'`).
- [ ] **Step 3: Implement.** Labels, exact copy:
  - Bridge card: `+ Investments and stakes`
  - Excel: `Investments and equity-method stakes`, note `non-traded investments after 21% tax`
  - Methodology: `plus cash, short- and long-term securities, equity-method stakes and non-traded investments (after an assumed 21% tax)`
- [ ] **Step 4: Verify everything**
  - `uv run ruff check app tests scripts && uv run mypy && uv run python -m pytest -q -m "not network"`: all pass. A changed golden value is acceptable only if its company files one of the two tags.
  - `npm --prefix web run lint && npm --prefix web test && npm --prefix web run build`: all pass.
  - `uv run python -m app.cli refresh AMZN && uv run python -m app.cli value AMZN`: about $149 (was $127.96, same price and filing). This writes to the local cache in `data/`.
- [ ] **Step 5: Commit** `fix: show non-traded investments in provenance, export and labels`
