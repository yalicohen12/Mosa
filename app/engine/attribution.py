"""Why did the value move? Sequential attribution of a value change to input groups (issue #15).

Starting from the "then" inputs, each group is swapped to its "now" values in a fixed order and the value is recomputed.
Each step's delta is the value after the swap minus the value before it, so the steps add up exactly to now - then.
The split depends on the order (a later group is measured on top of the earlier swaps); Shapley averaging over all
orders is a possible upgrade. Pure: no I/O, no FastAPI."""
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from typing import Generic, TypeVar

from pydantic import BaseModel

B = TypeVar("B")              # BaseInputs or RIBase (frozen dataclasses)
M = TypeVar("M", bound=BaseModel)  # Assumptions or RIAssumptions


@dataclass(frozen=True)
class Group:
    key: str
    label: str
    base_fields: tuple[str, ...] = ()        # company-data fields swapped on the base inputs
    assumption_fields: tuple[str, ...] = ()  # market fields swapped on the assumptions


@dataclass(frozen=True)
class Step:
    group: str
    label: str
    value_before: float
    value_after: float

    @property
    def delta(self) -> float:
        return self.value_after - self.value_before


@dataclass(frozen=True)
class Attribution(Generic[B, M]):
    value_then: float
    value_now: float
    steps: list[Step]
    skipped: list[str]  # groups whose "now" values were not applicable (e.g. invalid with the user's other inputs)


DCF_GROUPS: Sequence[Group] = (
    Group("fundamentals", "Revenue base (new filings)", base_fields=("revenue_ttm", "fiscal_year_end")),
    Group("net_debt", "Debt, leases and cash", base_fields=("debt", "leases", "minorities", "preferred", "cash",
                                                                       "equity_investments", "pension_deficit")),
    Group("shares", "Share count", base_fields=("diluted_shares",)),
    Group("macro", "Risk-free rate and equity risk premium", assumption_fields=("risk_free", "equity_risk_premium")),
)
RI_GROUPS: Sequence[Group] = (
    Group("fundamentals", "Book value (new filings)", base_fields=("book_value_ps", "tangible_bv_ps", "total_bv_ps")),
    Group("shares", "Share count", base_fields=("diluted_shares",)),
    Group("macro", "Risk-free rate", assumption_fields=("risk_free",)),
)


def attribute(value_of: Callable[[B, M], float], base_then: B, base_now: B, a_then: M, market_now: M,
              groups: Sequence[Group]) -> Attribution[B, M]:
    """`a_then` is the user's thesis; `market_now` supplies today's values for the groups' assumption fields.
    A group whose swap makes the assumptions invalid (e.g. terminal growth above a lower risk-free rate) is skipped,
    so the "now" value is always computable and the steps still sum to it."""
    base, a = base_then, a_then
    v0 = cur = value_of(base, a)
    steps, skipped = [], []
    for g in groups:
        nb = replace(base, **{f: getattr(base_now, f) for f in g.base_fields}) if g.base_fields else base
        na = a
        if g.assumption_fields:
            try:
                na = type(a).model_validate({**a.model_dump(), **{f: getattr(market_now, f) for f in g.assumption_fields}})
            except ValueError:
                skipped.append(g.key)
                continue
        nv = value_of(nb, na)
        steps.append(Step(g.key, g.label, cur, nv))
        base, a, cur = nb, na, nv
    return Attribution(value_then=v0, value_now=cur, steps=steps, skipped=skipped)


def mos(price: float | None, value: float | None) -> float | None:
    return 1 - price / value if price is not None and value is not None and value > 0 else None


def mos_split(price_then: float | None, value_then: float, price_now: float | None, value_now: float) -> tuple[float, float] | None:
    """Margin-of-safety change = value effect (price held at then) + price effect (value held at now); exact."""
    m0, m_mid, m1 = mos(price_then, value_then), mos(price_then, value_now), mos(price_now, value_now)
    if m0 is None or m_mid is None or m1 is None:
        return None
    return m_mid - m0, m1 - m_mid
