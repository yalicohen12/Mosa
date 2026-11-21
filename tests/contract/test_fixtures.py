"""The web fixtures (VITE_USE_FIXTURES=1) must match what the API returns, or fixture mode drifts from the real app (#37)."""
import json
from pathlib import Path

import pytest
from pydantic import BaseModel

from app.engine.residual_income import RIResult
from app.engine.schemas import MCConfig, MCResult, SensitivityGrid, ValuationResult
from app.services.provenance import Provenance

FIX = Path(__file__).resolve().parents[2] / "web" / "src" / "fixtures"
MODELS: dict[str, type[BaseModel]] = {
    "valuation.json": ValuationResult, "valuation-ri.json": RIResult, "sensitivity.json": SensitivityGrid,
    "sensitivity-ri.json": SensitivityGrid, "provenance.json": Provenance, "mc-config.json": MCConfig, "mc-result.json": MCResult,
}


@pytest.mark.parametrize("name", sorted(MODELS))
def test_fixture_validates(name: str) -> None:
    MODELS[name].model_validate(json.loads((FIX / name).read_text()))


def test_terminal_row_has_no_pv() -> None:
    from app.engine.dcf import value
    from tests.engine.test_dcf_golden import BASE, A
    t = value(BASE, A(), reverse=False).forecast_terminal
    assert t.pv_fcff is None and t.discount_factor is None and t.discount_period is None
