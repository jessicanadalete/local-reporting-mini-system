# ============================
# FILE: app.py
# ============================

import argparse
import pandas as pd
from pathlib import Path

from src.normalization import normalize_row
from src.quality import (
    build_quality_report,
    build_quality_report_all,
    save_summary_json,
)
from src.emailer import (
    build_email,
    build_email_all_with_breakdown,
    save_email_preview,
    send_email_smtp,
)
from src.xml_report import generate_report_xml

DEFAULT_CSV_PATH = "./data/transactions.csv"


def run_once(csv_path, month=None, output_root="./outputs", send_email=False):
    """
    Run the pipeline for ONE month:
      - normalize
      - quality report + summary.json
      - XML
      - email text + preview
      - optional SMTP send
    """
    df_raw = pd.read_csv(csv_path)

    df = df_raw.copy()
    df.columns = df.columns.str.strip().str.lower()

    normalized_df = df.apply(normalize_row, axis=1, result_type="expand")

    # infer month if not provided
    if month is None:
        ts = normalized_df.dropna(subset=["timestamp"])
        if ts.empty:
            raise ValueError(
                "Could not infer month because all timestamps are invalid/missing. Provide --month YYYY-MM."
            )
        month = ts["timestamp"].dt.strftime("%Y-%m").value_counts().idxmax()

    quality_report = build_quality_report(df, normalized_df, month)
    summary_path = save_summary_json(quality_report, output_root, month)

    subject, body = build_email(quality_report)

    xml_path = generate_report_xml(normalized_df, month, output_root=output_root)

    email_preview_path = save_email_preview(subject, body, output_root, month)

    if send_email:
        send_email_smtp(
            subject,
            body,
            to_email="test@example.com",
            attachment_path=xml_path,
        )

    return {
        "month": month,
        "xml_path": str(xml_path),
        "summary_path": str(summary_path),
        "email_preview_path": str(email_preview_path),
        "quality_report": quality_report,
        "subject": subject,
        "body": body,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["cli", "rest"], default="cli")
    parser.add_argument("--input", default=DEFAULT_CSV_PATH, help="Path to CSV")
    parser.add_argument("--month", default=None, help="YYYY-MM, or 'all' (optional)")
    parser.add_argument("--output", default="./outputs", help="Output root folder")
    parser.add_argument("--port", type=int, default=5000)
    parser.add_argument("--send-email", action="store_true")
    args = parser.parse_args()

    if args.mode == "cli":
        if args.month == "all":
            df_raw = pd.read_csv(args.input)
            df = df_raw.copy()
            df.columns = df.columns.str.strip().str.lower()

            normalized_df = df.apply(normalize_row, axis=1, result_type="expand")
            ts = normalized_df.dropna(subset=["timestamp"])

            if ts.empty:
                raise ValueError("All timestamps are invalid/missing. Can't infer months.")

            months = sorted(ts["timestamp"].dt.strftime("%Y-%m").unique())
            print(f"Found {len(months)} month(s): {', '.join(months)}\n")

            # ============================
            # GLOBAL (ALL)
            # ============================
            global_report = build_quality_report_all(df, normalized_df)

            summary_all = save_summary_json(global_report, args.output, "all_months")
            xml_all = generate_report_xml(normalized_df, month="all_months", output_root=args.output)

            # ============================
            # PER-MONTH (collect)
            # ============================
            monthly_payload = []
            for m in months:
                r = run_once(
                    args.input,
                    m,
                    args.output,
                    send_email=False,  # only send ALL when requested
                )
                monthly_payload.append(
                    (
                        m,
                        r["quality_report"],
                        {
                            "xml_path": r["xml_path"],
                            "summary_path": r["summary_path"],
                            "email_preview_path": r["email_preview_path"],
                        },
                    )
                )

            # ============================
            # ONE EMAIL (ALL) + breakdown
            # ============================
            subject_all, body_all = build_email_all_with_breakdown(global_report, monthly_payload)
            email_all_preview = save_email_preview(subject_all, body_all, args.output, "all_months")

            print("===== ALL =====")
            rows_in_scope = global_report.get("rows_in_month", 0)
            rows_incon = global_report.get(
                "rows_with_inconsistencies",
                global_report.get("total_inconsistencies", global_report.get("error_rows", 0)),
            )
            rows_incon_pct = global_report.get(
                "rows_with_inconsistencies_pct",
                global_report.get("total_inconsistencies_pct", global_report.get("error_rows_pct", 0.0)),
            )

            print(f"Rows in scope (raw): {rows_in_scope}")
            print(f"Rows with inconsistencies: {rows_incon} ({float(rows_incon_pct):.1f}%)")
            print("XML:", xml_all)
            print("Summary:", summary_all)
            print("Email preview:", email_all_preview)
            print()

            # Print the per-month blocks (same format)
            for m, qr, paths in monthly_payload:
                print(f"===== {m} =====")
                print(f"Rows in month: {qr.get('rows_in_month', 0)}")
                print(f"Rows exported: {qr.get('rows_out', 0)}")
                print(
                    f"Rows with inconsistencies: {qr.get('rows_with_inconsistencies', 0)} "
                    f"({float(qr.get('rows_with_inconsistencies_pct', 0.0)):.1f}%)"
                )
                print("Invalid:", qr.get("invalid_format_counts", {}))
                print("Missing:", {k: v for k, v in (qr.get("missing_raw_counts", {}) or {}).items() if int(v or 0) > 0})
                print(
                    f"Normalizations: timestamp={qr.get('timestamp_changed', 0)} ({qr.get('timestamp_changed_pct', 0):.1f}%), "
                    f"amount_brl={qr.get('amount_changed', 0)} ({qr.get('amount_changed_pct', 0):.1f}%)"
                )

                print("XML:", paths.get("xml_path", ""))
                print("Summary:", paths.get("summary_path", ""))
                print("Email preview:", paths.get("email_preview_path", ""))
                print()

            # Optional: send ONLY ALL email
            if args.send_email:
                send_email_smtp(
                    subject_all,
                    body_all,
                    to_email="test@example.com",
                    attachment_path=xml_all,
                )

            return

        # single month (or inferred)
        result = run_once(
            args.input,
            args.month,
            args.output,
            send_email=args.send_email,
        )

        print(result["quality_report"])
        print(result["subject"])
        print(result["body"])
        print("XML:", result["xml_path"])
        print("Summary:", result["summary_path"])
        print("Email preview:", result["email_preview_path"])

    else:
        # REST mode
        from src.api import app
        app.run(host="127.0.0.1", port=args.port, debug=False)


if __name__ == "__main__":
    main()