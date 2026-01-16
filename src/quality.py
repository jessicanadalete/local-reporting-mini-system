# ============================
# FILE: src/quality.py
# ============================

import re
import json
import pandas as pd
from pathlib import Path

CNPJ_REGEX = r"^\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}$"


def is_missing(x):
    return x is None or pd.isna(x) or str(x).strip() == ""


def is_valid_timestamp_format_raw(x):
    if is_missing(x):
        return False
    s = str(x).strip()
    return bool(
        re.match(r"^\d{2}-\d{2}-\d{4}$", s) or
        re.match(r"^\d{4}-\d{2}-\d{2}$", s) or
        re.match(r"^\d{4}-\d{2}-\d{2}[ T]\d{1,2}:\d{2}:\d{2}$", s)
    )


def is_valid_amount_format_raw(x):
    """
    Accepts common BRL raw formats as "format-valid":
      - 1234,56
      - 1.234,56
      - 1234.56
      - R$ 1.234,56
      - -1234,56
    """
    if is_missing(x):
        return False
    s = str(x).strip()

    # Must have at least one digit
    if not re.search(r"\d", s):
        return False

    # Allow currency symbol, spaces, sign, digits, comma, dot
    return bool(re.match(r"^[\sR\$\-\+\d\.,]+$", s))


def is_valid_merchant_id_format_raw(x):
    """
    Returns:
      - None  -> missing
      - True  -> matches CNPJ mask
      - False -> present but invalid mask
    """
    if is_missing(x):
        return None
    return bool(re.match(CNPJ_REGEX, str(x).strip()))


def pct(part, total):
    return 0.0 if total == 0 else (part / total) * 100


def build_quality_report(df_raw_clean, normalized_df, month):
    # Filter month using normalized timestamp (valid timestamps only)
    df_month_norm = normalized_df.dropna(subset=["timestamp"])
    df_month_norm = df_month_norm[df_month_norm["timestamp"].dt.strftime("%Y-%m") == month].copy()

    # Slice raw using same indexes
    df_month_raw = df_raw_clean.loc[df_month_norm.index].copy()

    rows_in_month = int(len(df_month_raw))
    rows_out = int(len(df_month_norm))
    den = rows_in_month if rows_in_month > 0 else 1

    # Missing values (raw) for all columns
    missing_raw_counts = {c: int(df_month_raw[c].apply(is_missing).sum()) for c in df_month_raw.columns}
    missing_raw_pct = {c: pct(missing_raw_counts[c], rows_in_month) for c in df_month_raw.columns}

    # Invalid formats (raw): timestamp / amount
    ts_invalid = int(
        (~df_month_raw["timestamp"].apply(is_valid_timestamp_format_raw) & ~df_month_raw["timestamp"].apply(is_missing)).sum()
    )
    amt_invalid = int(
        (~df_month_raw["amount_brl"].apply(is_valid_amount_format_raw) & ~df_month_raw["amount_brl"].apply(is_missing)).sum()
    )

    # MerchantId: explicit missing vs invalid format
    merchant_status = df_month_raw["merchant_id"].apply(is_valid_merchant_id_format_raw)
    mid_missing = int(merchant_status.isna().sum())
    mid_invalid = int((merchant_status == False).sum())

    invalid_format_counts = {
        "timestamp": ts_invalid,
        "amount_brl": amt_invalid,
        "merchant_id_missing": mid_missing,            
        "merchant_id_invalid_format": mid_invalid,     
    }
    invalid_format_pct = {
        "timestamp": pct(ts_invalid, rows_in_month),
        "amount_brl": pct(amt_invalid, rows_in_month),
        "merchant_id_missing": pct(mid_missing, rows_in_month),
        "merchant_id_invalid_format": pct(mid_invalid, rows_in_month),
    }

    # Duplicates by transaction_code (within month output)
    dup_count = int(df_month_norm.duplicated(subset=["transaction_code"]).sum())

    # Normalizations applied (format changed)
    timestamp_changed = int(df_month_norm.get("timestamp_changed", pd.Series([False] * len(df_month_norm))).fillna(False).sum())
    amount_changed = int(df_month_norm.get("amount_changed", pd.Series([False] * len(df_month_norm))).fillna(False).sum())

    timestamp_changed_pct = pct(timestamp_changed, rows_in_month)
    amount_changed_pct = pct(amount_changed, rows_in_month)

    merchant_missing = int(df_month_raw["merchant_id"].apply(is_missing).sum())
    merchant_invalid_format = int((merchant_status == False).sum())

    # Rows with inconsistencies:
    row_has_inconsistency = (
            df_month_raw["timestamp"].apply(is_missing)
            | df_month_raw["amount_brl"].apply(is_missing)
            | df_month_raw["merchant_id"].apply(is_missing)
            | ((~df_month_raw["timestamp"].apply(is_valid_timestamp_format_raw)) & (~df_month_raw["timestamp"].apply(is_missing)))
            | ((~df_month_raw["amount_brl"].apply(is_valid_amount_format_raw)) & (~df_month_raw["amount_brl"].apply(is_missing)))
            | ((merchant_status == False) & (~df_month_raw["merchant_id"].apply(is_missing)))
        )


    rows_with_inconsistencies = int(row_has_inconsistency.sum())
    rows_with_inconsistencies_pct = pct(rows_with_inconsistencies, rows_in_month)

    # Total adjustments = normalization changes + merchant issues (month scope)
    total_adjusts = int(timestamp_changed + amount_changed + merchant_missing + merchant_invalid_format)

    # Legacy "error_rows" (kept for compatibility): missing/invalid only (not counting "changed")
    key_missing = (
        df_month_raw["timestamp"].apply(is_missing)
        | df_month_raw["amount_brl"].apply(is_missing)
        | df_month_raw["merchant_id"].apply(is_missing)
    )
    key_invalid = (
        ((~df_month_raw["timestamp"].apply(is_valid_timestamp_format_raw)) & (~df_month_raw["timestamp"].apply(is_missing)))
        | ((~df_month_raw["amount_brl"].apply(is_valid_amount_format_raw)) & (~df_month_raw["amount_brl"].apply(is_missing)))
        | ((merchant_status == False) & (~df_month_raw["merchant_id"].apply(is_missing)))
    )
    error_rows = int((key_missing | key_invalid).sum())
    error_rows_pct = pct(error_rows, rows_in_month)

    alerts = []
    for col, cnt in missing_raw_counts.items():
        if cnt > 0:
            alerts.append(f"Missing {col}: {cnt} ({missing_raw_pct[col]:.1f}%)")
    if mid_missing > 0:
        alerts.append(f"Missing merchant_id: {mid_missing} ({invalid_format_pct['merchant_id_missing']:.1f}%)")
    if mid_invalid > 0:
        alerts.append(f"Invalid merchant_id format: {mid_invalid} ({invalid_format_pct['merchant_id_invalid_format']:.1f}%)")

    return {
        "month": month,
        "rows_in_month": rows_in_month,
        "rows_out": rows_out,
        "duplicates_transaction_code": dup_count,

        "missing_raw_counts": missing_raw_counts,
        "missing_raw_pct": missing_raw_pct,

        "invalid_format_counts": invalid_format_counts,
        "invalid_format_pct": invalid_format_pct,

        "error_rows": error_rows,
        "error_rows_pct": error_rows_pct,

        "timestamp_changed": timestamp_changed,
        "timestamp_changed_pct": timestamp_changed_pct,
        "amount_changed": amount_changed,
        "amount_changed_pct": amount_changed_pct,

        "merchant_id_missing": merchant_missing,
        "merchant_id_invalid_format": merchant_invalid_format,

        "rows_with_inconsistencies": rows_with_inconsistencies,
        "rows_with_inconsistencies_pct": rows_with_inconsistencies_pct,
        "total_adjusts": total_adjusts,

        "alerts": alerts,
    }

def build_quality_report_all(df_raw_clean, normalized_df):
    # ALL rows in the CSV
    rows_in = int(len(df_raw_clean))
    den = rows_in if rows_in > 0 else 1

    # rows_out = only reportable (valid timestamp)
    df_out = normalized_df.dropna(subset=["timestamp"]).copy()
    rows_out = int(len(df_out))

    # missing (raw) for all columns
    missing_raw_counts = {c: int(df_raw_clean[c].apply(is_missing).sum()) for c in df_raw_clean.columns}
    missing_raw_pct = {c: pct(missing_raw_counts[c], rows_in) for c in df_raw_clean.columns}

    # invalid formats (raw)
    ts_invalid = int((~df_raw_clean["timestamp"].apply(is_valid_timestamp_format_raw) & ~df_raw_clean["timestamp"].apply(is_missing)).sum())
    amt_invalid = int((~df_raw_clean["amount_brl"].apply(is_valid_amount_format_raw) & ~df_raw_clean["amount_brl"].apply(is_missing)).sum())

    merchant_status = df_raw_clean["merchant_id"].apply(is_valid_merchant_id_format_raw)
    merchant_missing = int(merchant_status.isna().sum())
    merchant_invalid_format = int((merchant_status == False).sum())

    invalid_format_counts = {
        "timestamp": ts_invalid,
        "amount_brl": amt_invalid,
        "merchant_id_missing": merchant_missing,            # kept for internal calc
        "merchant_id_invalid_format": merchant_invalid_format,
    }
    invalid_format_pct = {
        "timestamp": pct(ts_invalid, rows_in),
        "amount_brl": pct(amt_invalid, rows_in),
        "merchant_id_missing": pct(merchant_missing, rows_in),
        "merchant_id_invalid_format": pct(merchant_invalid_format, rows_in),
    }

    # normalization changes evidence (from normalized_df)
    timestamp_changed = int(normalized_df.get("timestamp_changed", pd.Series([False] * len(normalized_df))).fillna(False).sum())
    amount_changed = int(normalized_df.get("amount_changed", pd.Series([False] * len(normalized_df))).fillna(False).sum())

    timestamp_changed_pct = pct(timestamp_changed, rows_in)
    amount_changed_pct = pct(amount_changed, rows_in)

    # total adjustments (ALL scope)
    total_adjusts = int(timestamp_changed + amount_changed + merchant_missing + merchant_invalid_format)

    # rows_with_inconsistencies (ALL): any row with missing/invalid/changing/merchant issue
    # Rows with inconsistencies (ALL):
# Only missing/invalid/merchant issues (not normalization changes).
    row_has_inconsistency = (
        df_raw_clean["timestamp"].apply(is_missing)
        | df_raw_clean["amount_brl"].apply(is_missing)
        | df_raw_clean["merchant_id"].apply(is_missing)
        | ((~df_raw_clean["timestamp"].apply(is_valid_timestamp_format_raw)) & (~df_raw_clean["timestamp"].apply(is_missing)))
        | ((~df_raw_clean["amount_brl"].apply(is_valid_amount_format_raw)) & (~df_raw_clean["amount_brl"].apply(is_missing)))
        | ((merchant_status == False) & (~df_raw_clean["merchant_id"].apply(is_missing)))
    )


    rows_with_inconsistencies = int(row_has_inconsistency.sum())
    rows_with_inconsistencies_pct = pct(rows_with_inconsistencies, rows_in)

    alerts = []
    if ts_invalid > 0:
        alerts.append(f"Invalid timestamp format: {ts_invalid} ({invalid_format_pct['timestamp']:.1f}%)")
    if amt_invalid > 0:
        alerts.append(f"Invalid amount_brl format: {amt_invalid} ({invalid_format_pct['amount_brl']:.1f}%)")
    if merchant_invalid_format > 0:
        alerts.append(f"Invalid merchant_id format: {merchant_invalid_format} ({invalid_format_pct['merchant_id_invalid_format']:.1f}%)")
    if merchant_missing > 0:
        alerts.append(f"Missing merchant_id: {merchant_missing} ({invalid_format_pct['merchant_id_missing']:.1f}%)")

    return {
        "month": "ALL",
        "rows_in_month": rows_in,
        "rows_out": rows_out,

        "missing_raw_counts": missing_raw_counts,
        "missing_raw_pct": missing_raw_pct,

        "invalid_format_counts": invalid_format_counts,
        "invalid_format_pct": invalid_format_pct,

        "merchant_id_missing": merchant_missing,
        "merchant_id_invalid_format": merchant_invalid_format,

        "timestamp_changed": timestamp_changed,
        "timestamp_changed_pct": timestamp_changed_pct,
        "amount_changed": amount_changed,
        "amount_changed_pct": amount_changed_pct,

        "rows_with_inconsistencies": rows_with_inconsistencies,
        "rows_with_inconsistencies_pct": rows_with_inconsistencies_pct,
        "total_adjusts": total_adjusts,

        "alerts": alerts,
    }


def save_summary_json(quality_report, output_root, month):
    folder = "all_months" if month == "all_months" else month.replace("-", "")
    output_dir = Path(output_root) / folder
    output_dir.mkdir(parents=True, exist_ok=True)

    summary_path = output_dir / "summary.json"

    with open(summary_path, "w", encoding="utf-8") as f:
        json.dump(quality_report, f, indent=2, ensure_ascii=False)

    return summary_path
