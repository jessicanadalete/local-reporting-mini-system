# ============================
# FILE: src/normalization.py
# ============================

import re
import unicodedata
from datetime import datetime
from decimal import Decimal

CNPJ_REGEX = r"^\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}$"


def normalize_timestamp(date_str):
    s = str(date_str).strip()

    # Case 1: DD-MM-YYYY
    if re.match(r"^\d{2}-\d{2}-\d{4}$", s):
        return datetime.strptime(s, "%d-%m-%Y")

    # Case 2: YYYY-MM-DD (no time)
    if re.match(r"^\d{4}-\d{2}-\d{2}$", s):
        return datetime.strptime(s, "%Y-%m-%d")

    # Case 3: YYYY-MM-DD HH:MM:SS (space or T, 1-2 digit hour)
    if re.match(r"^\d{4}-\d{2}-\d{2}[ T]\d{1,2}:\d{2}:\d{2}$", s):
        s2 = s.replace("T", " ")
        return datetime.strptime(s2, "%Y-%m-%d %H:%M:%S")

    raise ValueError(f"Invalid timestamp format: {s}")


def normalize_amount_brl(value):
    v = str(value).strip()

    # keep only digits, comma, dot, minus
    v = re.sub(r"[^\d,\.\-]", "", v)

    # If last separator is comma → decimal comma
    if re.search(r",\d+$", v):
        v = v.replace(".", "").replace(",", ".")
    # If last separator is dot → decimal dot
    elif re.search(r"\.\d+$", v):
        v = v.replace(",", "")

    return Decimal(v)


def normalize_category(value):
    v = str(value).strip().lower()
    v = unicodedata.normalize("NFKD", v).encode("ascii", "ignore").decode()
    v = re.sub(r"[^a-z0-9]+", "_", v).strip("_")
    return v


def normalize_and_validate_cnpj(value_cnpj):
    if value_cnpj is None:
        return None, False

    s = str(value_cnpj).strip()

    # Validate exact mask
    if not re.match(CNPJ_REGEX, s):
        return None, False

    cnpj_digits = re.sub(r"\D", "", s)
    return cnpj_digits, True


def _canonical_ts_str(ts):
    return "" if ts is None else ts.strftime("%Y-%m-%d %H:%M:%S")


def _canonical_amt_str(amt):
    return "" if amt is None else f"{amt:.2f}"


def normalize_row(row):
    """
    Normalizes one raw row into the normalized schema.
    Also keeps raw fields for audit + computes "changed" flags:
      - timestamp_changed: raw string != canonical normalized timestamp string
      - amount_changed: raw string != canonical normalized amount string
    This makes comma/format differences count as inconsistencies.
    """
    ts_raw = row.get("timestamp")
    amt_raw = row.get("amount_brl")
    mid_raw = row.get("merchant_id")

    # CNPJ: keep rule (only populate in XML when valid)
    cnpj_digits, cnpj_ok = normalize_and_validate_cnpj(mid_raw)

    # timestamp safe
    try:
        ts = normalize_timestamp(ts_raw)
        ts_ok = True
    except Exception:
        ts = None
        ts_ok = False

    # amount safe
    try:
        amt = normalize_amount_brl(amt_raw)
        amt_ok = True
    except Exception:
        amt = None
        amt_ok = False

    # Changed flags (format-based inconsistency evidence)
    ts_changed = False
    if ts_ok and str(ts_raw).strip() != _canonical_ts_str(ts):
        ts_changed = True

    amt_changed = False
    if amt_ok and str(amt_raw).strip() != _canonical_amt_str(amt):
        amt_changed = True

    return {
        "transaction_code": row.get("transaction_code"),
        "status": row.get("status"),
        "timestamp": ts,
        "amount_brl": amt,
        "category": normalize_category(row.get("category")),

        "cnpj": cnpj_digits if cnpj_ok else None,
        "cnpj_valid": cnpj_ok,

        # audit fields
        "timestamp_raw": ts_raw,
        "amount_brl_raw": amt_raw,
        "merchant_id_raw": mid_raw,

        # validation flags
        "timestamp_ok": ts_ok,
        "amount_ok": amt_ok,

        # normalization evidence (format-based)
        "timestamp_changed": ts_changed,
        "amount_changed": amt_changed,
    }
