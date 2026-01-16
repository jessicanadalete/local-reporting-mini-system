# ============================
# FILE: src/emailer.py
# ============================

import smtplib
from pathlib import Path
from email.message import EmailMessage


def build_email(quality_report):
    """
    Build a plain-text email for a single scope (month or ALL),
    based on the keys produced by quality.py.
    """
    month = quality_report.get("month", "UNKNOWN")
    subject = f"Transactional Report — {month}"

    # Scope size (month vs ALL)
    rows_in = quality_report.get("rows_in_month")
    if rows_in is None:
        rows_in = quality_report.get("rows_in_csv", 0)
    rows_in = int(rows_in or 0)

    den = rows_in if rows_in > 0 else 1
    rows_out = int(quality_report.get("rows_out", 0) or 0)

    # Inconsistencies summary (with fallbacks)
    rows_incon = quality_report.get(
        "rows_with_inconsistencies",
        quality_report.get("total_inconsistencies", quality_report.get("error_rows", 0)),
    )
    rows_incon = int(rows_incon or 0)

    rows_incon_pct = quality_report.get(
        "rows_with_inconsistencies_pct",
        quality_report.get("total_inconsistencies_pct", quality_report.get("error_rows_pct", 0.0)),
    )
    rows_incon_pct = float(rows_incon_pct or 0.0)

    # Normalizations (changed)
    timestamp_changed = int(quality_report.get("timestamp_changed", 0) or 0)
    amount_changed = int(quality_report.get("amount_changed", 0) or 0)

    timestamp_changed_pct = quality_report.get("timestamp_changed_pct")
    if timestamp_changed_pct is None:
        timestamp_changed_pct = (timestamp_changed / den) * 100
    timestamp_changed_pct = float(timestamp_changed_pct or 0.0)

    amount_changed_pct = quality_report.get("amount_changed_pct")
    if amount_changed_pct is None:
        amount_changed_pct = (amount_changed / den) * 100
    amount_changed_pct = float(amount_changed_pct or 0.0)

    # Merchant issues
    merchant_missing = int(quality_report.get("merchant_id_missing", 0) or 0)
    merchant_invalid = int(quality_report.get("merchant_id_invalid_format", 0) or 0)

    # Total adjustments (changes + merchant issues)
    total_adjusts = quality_report.get("total_adjusts")
    if total_adjusts is None:
        total_adjusts = timestamp_changed + amount_changed + merchant_missing + merchant_invalid
    total_adjusts = int(total_adjusts or 0)

    # Invalid formats (raw input) — ONLY invalid formats
    inv = quality_report.get("invalid_format_counts", {}) or {}
    invp = quality_report.get("invalid_format_pct", {}) or {}

    ts_inv = int(inv.get("timestamp", 0) or 0)
    amt_inv = int(inv.get("amount_brl", 0) or 0)
    mid_inv = int(inv.get("merchant_id_invalid_format", merchant_invalid) or 0)

    ts_invp = invp.get("timestamp")
    if ts_invp is None:
        ts_invp = (ts_inv / den) * 100
    ts_invp = float(ts_invp or 0.0)

    amt_invp = invp.get("amount_brl")
    if amt_invp is None:
        amt_invp = (amt_inv / den) * 100
    amt_invp = float(amt_invp or 0.0)

    mid_invp = invp.get("merchant_id_invalid_format")
    if mid_invp is None:
        mid_invp = (mid_inv / den) * 100
    mid_invp = float(mid_invp or 0.0)

    # Missing values (raw)
    missing_counts = quality_report.get("missing_raw_counts", {}) or {}
    missing_pct = quality_report.get("missing_raw_pct", {}) or {}

    lines = []
    lines.append(f"Transactional Report — {month}")
    lines.append("=" * 40)
    lines.append("")

    # Summary
    lines.append("Summary")
    lines.append("-" * 20)
    lines.append(f"• Rows in scope (raw): {rows_in}")
    lines.append(f"• Transactions exported (XML): {rows_out}")
    lines.append(f"• Rows with inconsistencies (raw): {rows_incon} ({rows_incon_pct:.1f}%)")
    lines.append(f"• Total adjustments detected: {total_adjusts}")
    lines.append("")

    # Invalid formats (raw)
    lines.append("Invalid formats (raw input)")
    lines.append("-" * 20)
    lines.append(f"• Timestamp: {ts_inv} ({ts_invp:.1f}%)")
    lines.append(f"• Amount BRL: {amt_inv} ({amt_invp:.1f}%)")
    lines.append(f"• Merchant ID invalid format: {mid_inv} ({mid_invp:.1f}%)")
    lines.append("")

    # Missing values (raw)
    lines.append("Missing values (raw input)")
    lines.append("-" * 20)
    printed_any = False
    for col, cnt in missing_counts.items():
        try:
            cnt_i = int(cnt or 0)
        except Exception:
            cnt_i = 0
        if cnt_i > 0:
            pct_val = missing_pct.get(col)
            if pct_val is None:
                pct_val = (cnt_i / den) * 100
            lines.append(f"• {col}: {cnt_i} ({float(pct_val):.1f}%)")
            printed_any = True
    if not printed_any:
        lines.append("• None")
    lines.append("")

    # Normalizations (changed)
    lines.append("Normalizations applied (raw → normalized)")
    lines.append("-" * 20)
    lines.append(f"• Timestamp normalized (changed): {timestamp_changed} ({timestamp_changed_pct:.1f}%)")
    lines.append(f"• Amount BRL normalized (changed): {amount_changed} ({amount_changed_pct:.1f}%)")
    lines.append("")

    # Alerts (total)
    lines.append("Alerts")
    lines.append("-" * 20)
    lines.append(f"• Total inconsistencies detected: {rows_incon} row(s) ({rows_incon_pct:.1f}%)")
    lines.append(f"• Merchant ID issues: {merchant_missing} missing, {merchant_invalid} invalid format")
    lines.append("")

    lines.append("Notes")
    lines.append("-" * 20)
    lines.append("• MerchantId in XML is populated only when merchant_id matches the CNPJ mask.")
    lines.append("• This email was generated automatically.")

    body = "\n".join(lines)
    return subject, body


def build_email_all_with_breakdown(global_report, monthly_reports):
    """
    Build ONE email for ALL scope, then append a per-month breakdown
    using the same compact format shown in the CLI output.

    monthly_reports: list of tuples -> [(month_str, month_quality_report, month_paths_dict), ...]
    month_paths_dict keys expected:
      - xml_path
      - summary_path
      - email_preview_path
    """
    subject_all, body_all = build_email(global_report)

    lines = [body_all.rstrip(), "", "", "Per-month breakdown", "-" * 20]

    for month, qr, paths in monthly_reports:
        lines.append(f"===== {month} =====")
        lines.append(f"Rows in month: {qr.get('rows_in_month', 0)}")
        lines.append(f"Rows exported: {qr.get('rows_out', 0)}")

        # Inconsistencies
        rows_incon = qr.get("rows_with_inconsistencies", qr.get("error_rows", 0))
        rows_incon_pct = qr.get("rows_with_inconsistencies_pct", qr.get("error_rows_pct", 0.0))
        lines.append(f"Rows with inconsistencies: {rows_incon} ({float(rows_incon_pct):.1f}%)")

        # =========================
        # Invalid formats
        # =========================
        lines.append(f"Invalid formats: {qr.get('invalid_format_counts', {})}")

        # =========================
        # Missing values
        # =========================
        missing_nonzero = {
            k: v
            for k, v in (qr.get("missing_raw_counts", {}) or {}).items()
            if int(v or 0) > 0
        }
        lines.append(f"Missing: {missing_nonzero}")

        # =========================
        # Normalizations (raw → normalized)
        # =========================
        ts_ch = int(qr.get("timestamp_changed", 0) or 0)
        ts_ch_pct = float(qr.get("timestamp_changed_pct", 0.0) or 0.0)

        amt_ch = int(qr.get("amount_changed", 0) or 0)
        amt_ch_pct = float(qr.get("amount_changed_pct", 0.0) or 0.0)

        total_norm = ts_ch + amt_ch
        rows_in_month = qr.get("rows_in_month", 0) or 1
        total_norm_pct = (total_norm / rows_in_month) * 100

        lines.append(
            f"Normalizations: total={total_norm} ({total_norm_pct:.1f}%), "
            f"timestamp={ts_ch} ({ts_ch_pct:.1f}%), "
            f"amount_brl={amt_ch} ({amt_ch_pct:.1f}%)"
        )

        # =========================
        # Output artifacts
        # =========================
        lines.append(f"XML: {paths.get('xml_path', '')}")
        lines.append(f"Summary: {paths.get('summary_path', '')}")
        lines.append(f"Email preview: {paths.get('email_preview_path', '')}")
        lines.append("")


    return subject_all, "\n".join(lines).rstrip() + "\n"


def save_email_preview(subject, body, output_root, month):
    folder = "all_months" if month == "all_months" else month.replace("-", "")
    output_dir = Path(output_root) / folder
    output_dir.mkdir(parents=True, exist_ok=True)

    email_path = output_dir / "email_preview.txt"

    with open(email_path, "w", encoding="utf-8") as f:
        f.write(f"Subject: {subject}\n\n")
        f.write(body)

    return email_path


def send_email_smtp(subject, body, to_email, attachment_path=None):
    msg = EmailMessage()
    msg["From"] = "noreply@local.test"
    msg["To"] = to_email
    msg["Subject"] = subject
    msg.set_content(body)

    if attachment_path:
        with open(attachment_path, "rb") as f:
            msg.add_attachment(
                f.read(),
                maintype="application",
                subtype="xml",
                filename="report.xml",
            )

    with smtplib.SMTP("localhost", 1025) as smtp:
        smtp.send_message(msg)
