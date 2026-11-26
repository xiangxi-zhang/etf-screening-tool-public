"""
ETF Historical Price Data Fetcher (Stage 2)

All external data-source calls are centralized in this module.
Downstream stages should read from SQLite instead of calling AKShare directly.

Stage 2 scope:
- collect historical ETF prices
- clean and save CSV files
- store ETF information and prices in SQLite
"""

from __future__ import annotations

import sqlite3
import time
from pathlib import Path
from typing import Any

import pandas as pd
import yaml


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _project_path(path_value: str | Path) -> Path:
    """Return an absolute path, treating relative paths as project-root paths."""
    path = Path(path_value)
    if path.is_absolute():
        return path
    return PROJECT_ROOT / path


def _akshare_date(date_value: Any) -> str:
    """Convert config dates like 2026-06-18 into AKShare format 20260618."""
    return str(date_value).strip().replace("-", "")


def load_project_config(config_path: str | Path = "config/project_config.yaml") -> dict[str, Any]:
    """
    Read the project YAML config and return the Stage 2 settings.

    The YAML file remains the source of truth. Date strings are normalized to
    YYYYMMDD here because AKShare expects compact date values.
    """
    config_file = _project_path(config_path)
    if not config_file.exists():
        raise FileNotFoundError(f"Config file not found: {config_file}")

    with config_file.open("r", encoding="utf-8") as file:
        config = yaml.safe_load(file)

    data_source = config.get("data_source", {})
    price_adjustment = config.get("price_adjustment", {})

    return {
        "provider": data_source.get("provider", "akshare"),
        "adjust_method": price_adjustment.get("method", "hfq"),
        "date_ranges": {
            "full": {
                "start": _akshare_date(config["full_start_date"]),
                "end": _akshare_date(config["full_end_date"]),
            },
            "test": {
                "start": _akshare_date(config["test_start_date"]),
                "end": _akshare_date(config["test_end_date"]),
            },
            "analysis": {
                "start": _akshare_date(config["analysis_start_date"]),
                "end": _akshare_date(config["analysis_end_date"]),
            },
        },
        "benchmark_ticker": str(config.get("benchmark_etf", "510300")).strip(),
        "request_delay_seconds": float(data_source.get("request_delay_seconds", 1)),
        "refresh_existing_data": bool(data_source.get("refresh_existing_data", False)),
    }


def load_etf_list(etf_list_path: str | Path = "data/etf_list.xlsx") -> pd.DataFrame:
    """
    Read the ETF universe from Excel.

    dtype=str is important because ETF codes are identifiers, not numbers.
    """
    etf_file = _project_path(etf_list_path)
    if not etf_file.exists():
        raise FileNotFoundError(f"ETF list file not found: {etf_file}")

    etf_df = pd.read_excel(etf_file, dtype=str)

    required_columns = ["etf_code", "etf_name", "category", "role"]
    missing_columns = [col for col in required_columns if col not in etf_df.columns]
    if missing_columns:
        raise ValueError(
            "ETF list is missing required columns: " + ", ".join(missing_columns)
        )

    etf_df["etf_code"] = etf_df["etf_code"].astype(str).str.strip()
    etf_df["etf_name"] = etf_df["etf_name"].astype(str).str.strip()

    return etf_df


def fetch_etf_hist(
    symbol: str,
    start_date: str,
    end_date: str,
    adjust: str = "hfq",
) -> pd.DataFrame:
    """
    Fetch one ETF's daily historical price data from AKShare.

    Returns the raw AKShare DataFrame so callers can inspect the provider output.
    """
    try:
        import akshare as ak
    except ImportError as exc:
        raise ImportError(
            "AKShare is required for Stage 2 data collection. "
            "Install it with: pip install akshare"
        ) from exc

    symbol = str(symbol).strip()
    try:
        raw_df = ak.fund_etf_hist_em(
            symbol=symbol,
            period="daily",
            start_date=_akshare_date(start_date),
            end_date=_akshare_date(end_date),
            adjust=adjust,
        )
    except Exception as exc:
        raise RuntimeError(f"Failed to fetch ETF {symbol} from AKShare: {exc}") from exc

    if raw_df is None or raw_df.empty:
        raise ValueError(
            f"AKShare returned no rows for ETF {symbol} "
            f"from {start_date} to {end_date} with adjust={adjust}."
        )

    return raw_df


def clean_etf_price_df(
    raw_df: pd.DataFrame,
    etf_code: str,
    etf_name: str,
    data_source: str = "akshare",
    adjustment: str = "hfq",
) -> pd.DataFrame:
    """
    Convert raw AKShare ETF price data into the Stage 2 SQLite schema shape.
    """
    column_map = {
        "日期": "date",
        "开盘": "open",
        "收盘": "close",
        "最高": "high",
        "最低": "low",
        "成交量": "volume",
        "成交额": "amount",
    }

    clean_df = raw_df.rename(columns=column_map).copy()

    required_price_columns = ["date", "open", "close", "high", "low", "volume", "amount"]
    missing_columns = [col for col in required_price_columns if col not in clean_df.columns]
    if missing_columns:
        raise ValueError(
            "Raw ETF price data is missing required columns after rename: "
            + ", ".join(missing_columns)
        )

    clean_df["etf_code"] = str(etf_code).strip()
    clean_df["etf_name"] = str(etf_name).strip()
    clean_df["data_source"] = data_source
    clean_df["adjustment"] = adjustment

    clean_df["date"] = pd.to_datetime(clean_df["date"], errors="coerce").dt.strftime(
        "%Y-%m-%d"
    )

    numeric_columns = ["open", "high", "low", "close", "volume", "amount"]
    for column in numeric_columns:
        clean_df[column] = pd.to_numeric(clean_df[column], errors="coerce")

    output_columns = [
        "date",
        "etf_code",
        "etf_name",
        "open",
        "high",
        "low",
        "close",
        "volume",
        "amount",
        "data_source",
        "adjustment",
    ]

    clean_df = clean_df[output_columns]
    clean_df = clean_df.dropna(subset=["date", "close"])
    clean_df = clean_df.sort_values("date").reset_index(drop=True)

    return clean_df


def fetch_all_etfs(
    etf_df: pd.DataFrame,
    start_date: str,
    end_date: str,
    adjust: str = "hfq",
    raw_dir: str | Path = "data/raw",
    request_delay_seconds: float = 1,
) -> pd.DataFrame:
    """
    Fetch, clean, and save CSV price files for every ETF in the universe.

    If one ETF fails, the warning is printed and the remaining ETFs continue.
    """
    raw_path = _project_path(raw_dir)
    raw_path.mkdir(parents=True, exist_ok=True)

    all_price_frames: list[pd.DataFrame] = []
    total_etfs = len(etf_df)

    for position, (_, row) in enumerate(etf_df.iterrows(), start=1):
        etf_code = str(row["etf_code"]).strip()
        etf_name = str(row["etf_name"]).strip()
        print(f"[{position}/{total_etfs}] Fetching ETF {etf_code} - {etf_name}")

        try:
            raw_df = fetch_etf_hist(
                symbol=etf_code,
                start_date=start_date,
                end_date=end_date,
                adjust=adjust,
            )
            print(f"  Raw rows returned: {len(raw_df)}")

            clean_df = clean_etf_price_df(
                raw_df=raw_df,
                etf_code=etf_code,
                etf_name=etf_name,
                adjustment=adjust,
            )

            csv_path = raw_path / f"{etf_code}_prices.csv"
            clean_df.to_csv(csv_path, index=False, encoding="utf-8-sig")
            print(f"  Cleaned CSV saved: {csv_path}")

            all_price_frames.append(clean_df)
        except Exception as exc:
            print(f"  WARNING: Failed to fetch ETF {etf_code} - {etf_name}: {exc}")

        if request_delay_seconds > 0 and position < total_etfs:
            time.sleep(request_delay_seconds)

    if not all_price_frames:
        raise RuntimeError("No ETF price data was fetched successfully.")

    combined_df = pd.concat(all_price_frames, ignore_index=True)
    combined_df["etf_code"] = combined_df["etf_code"].astype(str)
    return combined_df


def save_to_sqlite(
    etf_info_df: pd.DataFrame,
    etf_price_df: pd.DataFrame,
    db_path: str | Path = "data/db/etf_prices.db",
) -> None:
    """
    Save ETF metadata and price data into the Stage 2 SQLite database.

    Stage 2 uses if_exists='replace' so reruns are simple and predictable.
    """
    database_path = _project_path(db_path)
    database_path.parent.mkdir(parents=True, exist_ok=True)

    etf_info_to_save = etf_info_df.copy()
    etf_price_to_save = etf_price_df.copy()

    etf_info_to_save["etf_code"] = etf_info_to_save["etf_code"].astype(str)
    etf_price_to_save["etf_code"] = etf_price_to_save["etf_code"].astype(str)

    with sqlite3.connect(database_path) as connection:
        etf_info_to_save.to_sql(
            "etf_info",
            connection,
            if_exists="replace",
            index=False,
            dtype={"etf_code": "TEXT"},
        )
        etf_price_to_save.to_sql(
            "etf_price",
            connection,
            if_exists="replace",
            index=False,
            dtype={"etf_code": "TEXT"},
        )

    print(f"SQLite save successful: {database_path}")
    print(f"  etf_info rows: {len(etf_info_to_save)}")
    print(f"  etf_price rows: {len(etf_price_to_save)}")


def main() -> None:
    """Run the full Stage 2 data collection workflow."""
    print("Stage 2 ETF price data collection started.")

    config = load_project_config()
    provider = config["provider"]
    adjust_method = config["adjust_method"]
    full_start_date = config["date_ranges"]["full"]["start"]
    full_end_date = config["date_ranges"]["full"]["end"]
    request_delay_seconds = config["request_delay_seconds"]

    if provider != "akshare":
        raise ValueError(f"Unsupported Stage 2 provider: {provider}")

    print(f"Provider: {provider}")
    print(f"Adjustment: {adjust_method}")
    print(f"Full period: {full_start_date} to {full_end_date}")

    etf_info_df = load_etf_list()
    print(f"Loaded ETF list rows: {len(etf_info_df)}")

    etf_price_df = fetch_all_etfs(
        etf_df=etf_info_df,
        start_date=full_start_date,
        end_date=full_end_date,
        adjust=adjust_method,
        raw_dir="data/raw",
        request_delay_seconds=request_delay_seconds,
    )

    print(f"Combined ETF price rows: {len(etf_price_df)}")
    save_to_sqlite(
        etf_info_df=etf_info_df,
        etf_price_df=etf_price_df,
        db_path="data/db/etf_prices.db",
    )

    print("Stage 2 ETF price data collection finished.")


if __name__ == "__main__":
    main()
