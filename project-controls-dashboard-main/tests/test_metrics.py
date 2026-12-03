"""Tests for the EVM/forecast calculation functions."""

from __future__ import annotations

import math

import pandas as pd
import pytest

from src.metrics import add_performance_indices, forecast_completion_date, project_summary


def _timeseries(pv, ev, ac):
    return pd.DataFrame({
        "period": [1],
        "period_label": [pd.Timestamp("2026-01-01")],
        "planned_value_cum": [pv],
        "earned_value_cum": [ev],
        "actual_cost_cum": [ac],
    })


def test_add_performance_indices_basic():
    out = add_performance_indices(_timeseries(100.0, 90.0, 120.0))
    assert out.loc[0, "sv"] == pytest.approx(-10.0)
    assert out.loc[0, "cv"] == pytest.approx(-30.0)
    assert out.loc[0, "spi"] == pytest.approx(0.9)
    assert out.loc[0, "cpi"] == pytest.approx(0.75)


def test_add_performance_indices_zero_denominator_guard():
    out = add_performance_indices(_timeseries(0.0, 90.0, 0.0))
    assert math.isnan(out.loc[0, "spi"])
    assert math.isnan(out.loc[0, "cpi"])


def test_project_summary_basic_evm_figures():
    summary = project_summary(_timeseries(1000.0, 900.0, 1200.0), bac=10_000.0)
    assert summary["spi"] == pytest.approx(0.9)
    assert summary["cpi"] == pytest.approx(0.75)
    assert summary["eac"] == pytest.approx(10_000.0 / 0.75)
    assert summary["vac"] == pytest.approx(10_000.0 - 10_000.0 / 0.75)
    assert summary["sv"] == pytest.approx(-100.0)
    assert summary["cv"] == pytest.approx(-300.0)
    assert summary["percent_complete"] == pytest.approx(9.0)


def test_project_summary_zero_cpi_keeps_eac_unassessed():
    summary = project_summary(_timeseries(100.0, 0.0, 50.0), bac=1000.0)
    assert summary["cpi"] == 0.0
    assert math.isnan(summary["eac"])
    assert math.isnan(summary["etc"])
    assert math.isnan(summary["vac"])


def test_project_summary_zero_percentage_denominators():
    summary = project_summary(_timeseries(0.0, 100.0, 50.0), bac=1000.0)
    assert math.isnan(summary["sv_pct"])
    zero_ev = project_summary(_timeseries(100.0, 0.0, 0.0), bac=1000.0)
    assert math.isnan(zero_ev["cv_pct"])


def test_project_summary_raises_on_no_actuals():
    df = pd.DataFrame({
        "period": [1], "period_label": [pd.Timestamp("2026-01-01")],
        "planned_value_cum": [1000.0], "earned_value_cum": [None], "actual_cost_cum": [None],
    })
    with pytest.raises(ValueError):
        project_summary(df, bac=10_000.0)


def test_forecast_completion_date_normal():
    forecast = forecast_completion_date(0.5, "2026-01-01", "2026-01-11")
    assert forecast == pd.Timestamp("2026-01-21")


@pytest.mark.parametrize("bad_spi", [None, 0, -0.5, float("nan")])
def test_forecast_completion_date_none_on_invalid_spi(bad_spi):
    assert forecast_completion_date(bad_spi, "2026-01-01", "2026-01-11") is None
