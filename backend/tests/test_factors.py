"""Factor construction and regression diagnostics."""

from __future__ import annotations

import numpy as np
import pytest

from app.core import factors


def test_factor_regression_shape_and_statistics():
    out = factors.regress("QLX-ALPHA")
    assert out["factors"] == ["MKT", "SMB", "HML", "RMW", "CMA"]
    assert [row["factor"] for row in out["loadings"]] == ["const", "MKT", "SMB", "HML", "RMW", "CMA"]
    assert len(out["model_comparison"]["rows"]) == 5
    assert out["rolling_exposures"]["window"] == 252
    assert len(out["rolling_exposures"]["series"]) == 5
    for row in out["loadings"]:
        assert row["ci_low"] <= row["coefficient"] <= row["ci_high"]
        assert row["std_error"] > 0
        assert 0.0 <= row["p_value"] <= 1.0
        assert row["t_stat"] == pytest.approx(row["coefficient"] / row["std_error"], rel=1e-6)
    assert 0.0 <= out["fit"]["r_squared"] <= 1.0
    assert 0.0 <= out["fit"]["f_pvalue"] <= 1.0
    assert out["window"]["observations"] > 1000
    assert out["diagnostics"]["durbin_watson"] > 0
    assert out["model"]["hac_maxlags"] >= 0


def test_factor_definitions_and_correlation_matrix():
    out = factors.regress("QLX-BRAVO", factors_requested=["MKT", "MOM"])
    assert set(out["factor_definitions"]) == {"MKT", "MOM"}
    matrix = np.array(out["factor_correlation"]["matrix"])
    assert matrix.shape == (2, 2)
    assert np.allclose(np.diag(matrix), 1.0)
    assert np.allclose(matrix, matrix.T)


def test_factor_signal_does_not_use_future_returns(monkeypatch):
    """Truncating the sample must not change historical momentum factor values."""
    from app.core import data as data_module

    full_factors, _ = factors.build_factors()
    original_align = data_module.align_closes

    def truncated_align(tickers, start=None, end=None):
        full = original_align(tickers, start, end)
        return full.iloc[:-30]

    monkeypatch.setattr(data_module, "align_closes", truncated_align)
    truncated_factors, _ = factors.build_factors()
    overlap = full_factors.index.intersection(truncated_factors.index)
    assert len(overlap) > 500
    assert np.allclose(
        full_factors.loc[overlap, "MOM"].to_numpy(),
        truncated_factors.loc[overlap, "MOM"].to_numpy(),
    )


def test_factor_regression_rejects_unknown_factor():
    with pytest.raises(Exception):
        factors.regress("QLX-ALPHA", factors_requested=["NOPE"])


def test_market_factor_uses_excess_returns(monkeypatch):
    from app.core import data as data_module

    full, _ = factors.build_factors(risk_free=0.0)
    excess, _ = factors.build_factors(risk_free=0.10)
    diff = (full["MKT"] - excess["MKT"]).dropna()
    assert np.allclose(diff.to_numpy(), 0.10 / 252, rtol=1e-9)
