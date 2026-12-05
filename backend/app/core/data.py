"""Dataset registry: bundled synthetic demo series and validated CSV uploads.

All bundled series are synthetic (see backend/data/demo/metadata.json). Uploaded
files are user-provided and are stored under backend/data/uploads with a
server-generated identifier; the original filename is never used as a path.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import re
import secrets
from dataclasses import dataclass
from datetime import date, datetime, timezone
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

from .errors import DataError, InsufficientDataError

BASE_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = Path(os.getenv("QUANTLAB_DATA_DIR", BASE_DIR / "data"))
if not DATA_DIR.is_absolute():
    DATA_DIR = (BASE_DIR / DATA_DIR).resolve()
DEMO_DIR = DATA_DIR / "demo"
UPLOAD_DIR = DATA_DIR / "uploads"
UPLOAD_TICKER_RE = re.compile(r"^UP-[A-F0-9]{10}$")
DEMO_TICKER_RE = re.compile(r"^QLX-[A-Z]+$")
try:
    MAX_UPLOAD_MB = max(1, min(int(os.getenv("QUANTLAB_MAX_UPLOAD_MB", "5")), 50))
except ValueError:
    MAX_UPLOAD_MB = 5
MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024
MIN_OBSERVATIONS = 60
REQUIRED_COLUMNS = ("date", "close")
SUPPORTED_UPLOAD_SUFFIXES = (".csv", ".parquet")


@dataclass(frozen=True)
class DatasetMeta:
    ticker: str
    name: str
    sector: str
    asset_class: str
    source: str
    is_synthetic: bool
    frequency: str
    start: str
    end: str
    observations: int
    fingerprint: str = ""
    version: int = 1
    adjustment: str = "unknown"
    license: str = ""


def _read_metadata() -> dict:
    path = DEMO_DIR / "metadata.json"
    if not path.exists():
        raise DataError(
            "Bundled demo data is missing. Run backend/scripts/generate_demo_data.py."
        )
    return json.loads(path.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def demo_metadata() -> dict:
    return _read_metadata()


def benchmark_ticker() -> str:
    return demo_metadata()["benchmark"]


def is_synthetic_ticker(ticker: str) -> bool:
    return bool(DEMO_TICKER_RE.match(str(ticker).upper()))


def notice_for(ticker: str) -> dict:
    """Provenance notice appropriate to a single primary series."""
    resolved = resolve_ticker(ticker)
    if is_synthetic_ticker(resolved):
        return dataset_notice()
    return {
        "dataset_id": resolved,
        "label": "User-uploaded dataset",
        "is_synthetic": False,
        "source": "User CSV upload",
        "source_url": None,
        "license": "User-provided; verify redistribution rights",
        "frequency": "daily",
        "price_field": "close",
        "disclaimer": (
            "This series was uploaded by the user. QuantLab validates format and basic "
            "integrity but does not verify accuracy, adjustment status, or licensing. "
            "Benchmark-relative statistics use the bundled synthetic index when its "
            "dates overlap."
        ),
    }


def notice_for_many(tickers: list[str]) -> dict:
    """Provenance notice for a multi-asset universe."""
    resolved = [resolve_ticker(ticker) for ticker in tickers]
    synthetic = [is_synthetic_ticker(ticker) for ticker in resolved]
    if synthetic and all(synthetic):
        return dataset_notice()
    has_synthetic = any(synthetic)
    return {
        "dataset_id": "mixed-universe" if has_synthetic else "user-universe",
        "label": "Mixed synthetic and user-uploaded data" if has_synthetic else "User-uploaded datasets",
        "is_synthetic": False,
        "source": "User CSV upload(s)" + (" and QuantLab synthetic demo" if has_synthetic else ""),
        "source_url": None,
        "license": "Mixed; verify redistribution rights for uploaded series",
        "frequency": "daily",
        "price_field": "close",
        "disclaimer": (
            "This universe mixes user-provided series with the synthetic QuantLab "
            "demonstration dataset." if has_synthetic else
            "These series were uploaded by the user; QuantLab validates format but not accuracy or licensing."
        ),
    }


def file_fingerprint(path: Path) -> str:
    """SHA-256 of the canonical normalized CSV representation."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def dataset_fingerprint(ticker: str) -> str:
    resolved = resolve_ticker(ticker)
    if is_synthetic_ticker(resolved):
        asset = _demo_asset(resolved)
        return file_fingerprint(DEMO_DIR / asset["file"])
    df, meta = _load_upload(resolved)
    if meta.get("sha256"):
        return str(meta["sha256"])
    return hashlib.sha256(df.to_csv(index=False).encode("utf-8")).hexdigest()


def describe_dataset(ticker: str) -> dict:
    """Provenance descriptor for a demo or uploaded series."""
    resolved = resolve_ticker(ticker)
    if is_synthetic_ticker(resolved):
        asset = _demo_asset(resolved)
        return {
            "ticker": resolved,
            "name": asset["name"],
            "sector": asset["sector"],
            "asset_class": "Synthetic index" if asset["sector"] == "Index" else "Synthetic equity",
            "source": "QuantLab synthetic demo (deterministic seed)",
            "is_synthetic": True,
            "frequency": "daily",
            "start": asset["start"],
            "end": asset["end"],
            "observations": asset["observations"],
            "fingerprint": dataset_fingerprint(resolved),
            "version": 1,
            "provider": "QuantLab synthetic generator",
            "license": "Apache-2.0",
            "adjustment": "synthetic total-price series; no corporate actions",
            "retrieved_at": demo_metadata().get("generated_at"),
        }
    df, meta = _load_upload(resolved)
    source = f"User {str(meta.get('original_format', 'csv')).upper()} upload"
    return {
        "ticker": resolved,
        "name": meta.get("original_filename", "Uploaded dataset"),
        "sector": "User upload",
        "asset_class": "User-provided",
        "source": source,
        "is_synthetic": False,
        "frequency": "daily",
        "start": str(df["date"].iloc[0].date()),
        "end": str(df["date"].iloc[-1].date()),
        "observations": int(len(df)),
        "fingerprint": meta.get("sha256") or dataset_fingerprint(resolved),
        "version": int(meta.get("version", 1)),
        "provider": meta.get("provider", "User CSV upload"),
        "license": meta.get("license", "User-provided"),
        "adjustment": meta.get("adjustment", "unknown; user responsibility"),
        "retrieved_at": meta.get("uploaded_at"),
    }


def dataset_notice() -> dict:
    meta = demo_metadata()
    return {
        "dataset_id": meta["dataset_id"],
        "label": meta["label"],
        "is_synthetic": meta["is_synthetic"],
        "source": meta["source"],
        "source_url": meta["source_url"],
        "license": meta["license"],
        "frequency": meta["frequency"],
        "price_field": meta["price_field"],
        "disclaimer": meta["disclaimer"],
    }


def _safe_read_csv(path: Path) -> pd.DataFrame:
    try:
        df = pd.read_csv(path)
    except Exception as exc:  # pragma: no cover - defensive
        raise DataError(f"Could not read dataset file: {exc}") from exc
    return _normalize_frame(df, source=path.name)


def _normalize_frame(df: pd.DataFrame, *, source: str) -> pd.DataFrame:
    lower = {c: str(c).strip().lower() for c in df.columns}
    df = df.rename(columns=lower)
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise DataError(
            f"{source}: missing required column(s) {', '.join(missing)}. "
            "Provide at least `date` and `close`."
        )
    out = pd.DataFrame()
    out["date"] = pd.to_datetime(df["date"], errors="coerce", utc=False)
    for col in ("open", "high", "low", "close", "volume"):
        if col in df.columns:
            out[col] = pd.to_numeric(df[col], errors="coerce")
        else:
            out[col] = np.nan
    bad_dates = int(out["date"].isna().sum())
    if bad_dates and bad_dates == len(out):
        raise DataError(f"{source}: no parseable dates found.")
    out = out.dropna(subset=["date", "close"])
    out = out[out["close"] > 0]
    if out.empty:
        raise DataError(f"{source}: no valid rows with a positive close price.")
    out = out.drop_duplicates(subset=["date"], keep="last").sort_values("date")
    out = out.reset_index(drop=True)
    return out


def _demo_asset(ticker: str) -> dict:
    for asset in demo_metadata()["assets"]:
        if asset["ticker"] == ticker:
            return asset
    raise DataError(f"Unknown ticker '{ticker}'.")


@lru_cache(maxsize=64)
def _load_demo(ticker: str) -> pd.DataFrame:
    asset = _demo_asset(ticker)
    path = DEMO_DIR / asset["file"]
    if not path.exists():
        raise DataError(f"Data file for {ticker} is missing.")
    df = _safe_read_csv(path)
    if df.empty:
        raise DataError(f"Dataset {ticker} is empty.")
    return df


def _upload_meta_path(ticker: str) -> Path:
    return UPLOAD_DIR / f"{ticker}.meta.json"


def _load_upload(ticker: str) -> tuple[pd.DataFrame, dict]:
    if not UPLOAD_TICKER_RE.match(ticker):
        raise DataError(f"Invalid uploaded dataset identifier '{ticker}'.")
    path = UPLOAD_DIR / f"{ticker}.csv"
    meta_path = _upload_meta_path(ticker)
    if not path.exists():
        raise DataError(f"Uploaded dataset '{ticker}' was not found.")
    df = _safe_read_csv(path)
    meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
    return df, meta


def resolve_ticker(ticker: str) -> str:
    ticker = (ticker or "").strip().upper()
    if DEMO_TICKER_RE.match(ticker):
        _demo_asset(ticker)
        return ticker
    if UPLOAD_TICKER_RE.match(ticker):
        return ticker
    raise DataError(f"Unknown or malformed ticker '{ticker}'.")


def load_prices(ticker: str, start: date | str | None = None, end: date | str | None = None) -> pd.DataFrame:
    """Load a price frame with a DatetimeIndex. Filters dates inclusively."""
    ticker = resolve_ticker(ticker)
    if UPLOAD_TICKER_RE.match(ticker):
        df, _ = _load_upload(ticker)
    else:
        df = _load_demo(ticker).copy()
    if start is not None:
        df = df[df["date"] >= pd.Timestamp(start)]
    if end is not None:
        df = df[df["date"] <= pd.Timestamp(end)]
    df = df.reset_index(drop=True)
    if df.empty:
        raise DataError("No observations in the selected date range.")
    return df.set_index("date")


def load_close(
    ticker: str,
    start: date | str | None = None,
    end: date | str | None = None,
    min_obs: int = MIN_OBSERVATIONS,
) -> pd.Series:
    df = load_prices(ticker, start, end)
    close = df["close"].astype(float).dropna()
    close.name = resolve_ticker(ticker)
    if len(close) < min_obs:
        raise InsufficientDataError(
            f"{close.name} has {len(close)} observations in the selected range; "
            f"at least {min_obs} are required.",
            required=min_obs,
            available=len(close),
        )
    return close


def load_returns(
    ticker: str,
    start: date | str | None = None,
    end: date | str | None = None,
    min_obs: int = MIN_OBSERVATIONS,
) -> pd.Series:
    close = load_close(ticker, start, end, min_obs=min_obs + 1)
    ret = close.pct_change().dropna()
    ret.name = str(ticker).upper()
    return ret


def align_closes(tickers: list[str], start=None, end=None) -> pd.DataFrame:
    if not tickers:
        raise DataError("Select at least one ticker.")
    series = {}
    for ticker in dict.fromkeys(tickers):
        close = load_close(ticker, start, end)
        series[resolve_ticker(ticker)] = close
    frame = pd.concat(series, axis=1, join="inner").dropna()
    if len(frame) < MIN_OBSERVATIONS:
        raise InsufficientDataError(
            f"Only {len(frame)} common observations across the selected tickers; "
            f"at least {MIN_OBSERVATIONS} are required.",
            required=MIN_OBSERVATIONS,
            available=len(frame),
        )
    return frame


def list_datasets() -> list[DatasetMeta]:
    items: list[DatasetMeta] = []
    for asset in demo_metadata()["assets"]:
        items.append(
            DatasetMeta(
                ticker=asset["ticker"],
                name=asset["name"],
                sector=asset["sector"],
                asset_class="Synthetic equity"
                if asset["sector"] != "Index"
                else "Synthetic index",
                source="QuantLab synthetic demo",
                is_synthetic=True,
                frequency="daily",
                start=asset["start"],
                end=asset["end"],
                observations=asset["observations"],
                fingerprint=file_fingerprint(DEMO_DIR / asset["file"]),
                version=1,
                adjustment="synthetic total-price series",
                license="Apache-2.0",
            )
        )
    if UPLOAD_DIR.exists():
        for meta_path in sorted(UPLOAD_DIR.glob("*.meta.json")):
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                continue
            items.append(
                DatasetMeta(
                    ticker=meta["ticker"],
                    name=meta.get("original_filename", "Uploaded dataset"),
                    sector="User upload",
                    asset_class="User-provided",
                    source=f"User {str(meta.get('original_format', 'csv')).upper()} upload",
                    is_synthetic=False,
                    frequency="daily",
                    start=meta.get("start", ""),
                    end=meta.get("end", ""),
                    observations=int(meta.get("observations", 0)),
                    fingerprint=meta.get("sha256", ""),
                    version=int(meta.get("version", 1)),
                    adjustment=meta.get("adjustment", "unknown"),
                    license=meta.get("license", "User-provided"),
                )
            )
    return items


def _read_upload_bytes(filename: str, contents: bytes) -> pd.DataFrame:
    suffix = Path(filename).suffix.lower()
    if suffix not in SUPPORTED_UPLOAD_SUFFIXES:
        raise DataError("Only CSV and Parquet files are accepted.")
    try:
        if suffix == ".parquet":
            try:
                return pd.read_parquet(io.BytesIO(contents))
            except ImportError as exc:  # pragma: no cover - depends on optional engine
                raise DataError(
                    "Parquet support requires the optional pyarrow dependency. "
                    "Install backend/requirements.txt or upload CSV instead."
                ) from exc
        return pd.read_csv(io.BytesIO(contents))
    except DataError:
        raise
    except Exception as exc:
        raise DataError(f"Could not parse {suffix[1:].upper()}: {exc}") from exc


def save_upload(filename: str, contents: bytes) -> DatasetMeta:
    if not contents:
        raise DataError("Uploaded file is empty.")
    if len(contents) > MAX_UPLOAD_BYTES:
        raise DataError(
            f"Upload exceeds the {MAX_UPLOAD_BYTES // (1024 * 1024)} MB limit."
        )
    raw = _read_upload_bytes(filename, contents)
    lower_cols = {str(c).strip().lower() for c in raw.columns}
    if "ticker" in lower_cols and "close" in lower_cols:
        ticker_col = next(c for c in raw.columns if str(c).strip().lower() == "ticker")
        if raw[ticker_col].nunique(dropna=True) > 1:
            raise DataError(
                "Multi-ticker CSVs are not supported. Upload one series with "
                "`date` and `close` columns."
            )
    df = _normalize_frame(raw, source=Path(filename).name)
    if len(df) < MIN_OBSERVATIONS:
        raise InsufficientDataError(
            f"Dataset has {len(df)} valid rows; at least {MIN_OBSERVATIONS} are required.",
            required=MIN_OBSERVATIONS,
            available=len(df),
        )
    # `_normalize_frame` already dropped non-positive closes; only non-finite
    # values survive it and must be rejected here.
    non_finite = int((~np.isfinite(df["close"])).sum())
    if non_finite:
        raise DataError("Close column contains non-finite values.")
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    ticker = f"UP-{secrets.token_hex(5).upper()}"
    stored = UPLOAD_DIR / f"{ticker}.csv"
    df.to_csv(stored, index=False)
    fingerprint = file_fingerprint(stored)
    meta = {
        "ticker": ticker,
        "original_filename": Path(filename).name[:200],
        "uploaded_at": datetime.now(timezone.utc).isoformat(),
        "start": str(df["date"].iloc[0].date()),
        "end": str(df["date"].iloc[-1].date()),
        "observations": int(len(df)),
        "rows_dropped": int(len(raw) - len(df)),
        "source": "User upload",
        "provider": "User upload",
        "is_synthetic": False,
        "license": "User-provided; verify redistribution rights",
        "adjustment": "unknown; user responsibility (splits/dividends may not be adjusted)",
        "sha256": fingerprint,
        "version": 1,
        "original_format": Path(filename).suffix.lower().lstrip("."),
        "missing_values": {col: int(df[col].isna().sum()) for col in ("open", "high", "low", "close", "volume") if col in df},
    }
    _upload_meta_path(ticker).write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return DatasetMeta(
        ticker=ticker,
        name=meta["original_filename"],
        sector="User upload",
        asset_class="User-provided",
        source="User upload",
        is_synthetic=False,
        frequency="daily",
        start=meta["start"],
        end=meta["end"],
        observations=meta["observations"],
        fingerprint=fingerprint,
        version=1,
        adjustment="unknown; user responsibility",
        license="User-provided",
    )


def quality_report(ticker: str, start=None, end=None) -> dict:
    """Data integrity and descriptive report for one series.

    Business-day gaps are counted against a Mon-Fri calendar, not an exchange
    calendar. A real exchange calendar requires provider metadata that user
    uploads do not carry, so gaps are reported as diagnostics, not errors.
    """
    resolved = resolve_ticker(ticker)
    frame = load_prices(resolved, start, end)
    close = frame["close"].astype(float)
    returns = close.pct_change().dropna()
    calendar = pd.bdate_range(frame.index.min(), frame.index.max())
    missing_bdays = int(len(calendar.difference(frame.index)))
    duplicate_dates = 0
    if UPLOAD_TICKER_RE.match(resolved):
        raw_path = UPLOAD_DIR / f"{resolved}.csv"
        try:
            raw = pd.read_csv(raw_path)
            parsed = pd.to_datetime(raw.get("date"), errors="coerce")
            duplicate_dates = int(parsed.duplicated().sum())
        except Exception:
            duplicate_dates = 0
    column_missing = {col: int(frame[col].isna().sum()) for col in frame.columns}
    ohlc_present = all(col in frame for col in ("open", "high", "low"))
    invalid_high_low = int((frame["high"] < frame["low"]).sum()) if ohlc_present else 0
    nonpositive = int((close <= 0).sum())
    warnings: list[str] = []
    if missing_bdays:
        warnings.append(f"{missing_bdays} weekday gaps versus a Mon-Fri calendar (holidays are expected).")
    if duplicate_dates:
        warnings.append(f"{duplicate_dates} duplicate dates were collapsed server-side (last value kept).")
    if invalid_high_low:
        warnings.append(f"{invalid_high_low} rows have high < low.")
    if len(returns) > 1 and float(returns.std(ddof=1)) == 0:
        warnings.append("Returns have zero variance; risk metrics will be degenerate.")
    extreme = int((returns.abs() > 0.2).sum()) if len(returns) else 0
    if extreme:
        warnings.append(f"{extreme} daily absolute moves exceed 20%; verify splits and data errors.")
    return {
        "ticker": resolved,
        "dataset": describe_dataset(resolved),
        "coverage": {
            "start": str(frame.index[0].date()),
            "end": str(frame.index[-1].date()),
            "observations": int(len(frame)),
            "expected_business_days": int(len(calendar)),
            "missing_business_days": missing_bdays,
            "duplicate_dates_in_source": duplicate_dates,
        },
        "missing_values": column_missing,
        "quality": {
            "nonpositive_close": nonpositive,
            "invalid_high_low": invalid_high_low,
            "extreme_returns_over_20pct": extreme,
            "returns_observations": int(len(returns)),
        },
        "descriptive": {
            "first_close": float(close.iloc[0]),
            "last_close": float(close.iloc[-1]),
            "min_close": float(close.min()),
            "max_close": float(close.max()),
            "mean_daily_return": float(returns.mean()) if len(returns) else 0.0,
            "daily_volatility": float(returns.std(ddof=1)) if len(returns) > 1 else 0.0,
            "annualized_volatility": metrics_annualized(returns),
            "skewness": float(returns.skew()) if len(returns) > 2 else None,
            "excess_kurtosis": float(returns.kurt()) if len(returns) > 3 else None,
            "best_day": float(returns.max()) if len(returns) else None,
            "worst_day": float(returns.min()) if len(returns) else None,
        },
        "warnings": warnings,
        "method": "Descriptive statistics on normalized close prices; weekday gaps use a Mon-Fri calendar.",
        "data_notice": notice_for(resolved),
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


def metrics_annualized(returns: pd.Series) -> float:
    """Local annualized volatility to avoid a circular import with metrics.py."""
    if len(returns) < 2:
        return 0.0
    return float(returns.std(ddof=1) * (252 ** 0.5))
