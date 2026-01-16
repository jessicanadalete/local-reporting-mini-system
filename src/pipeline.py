# =========================================================
# Pipeline Module
# =========================================================

# Import libraries
import pandas as pd
from    src.normalization   import normalize_row
from    src.quality         import build_quality_report
from    src.emailer         import build_email
from    src.xml_report      import generate_report_xml

# Main pipeline function
def run_pipeline(input_csv, output_root, month=None):
    df_raw = pd.read_csv(input_csv)
    df = df_raw.copy()
    df.columns = df.columns.str.strip().str.lower()

    normalized_df = df.apply(normalize_row, axis=1, result_type="expand")

    if month is None:
        month = (
            normalized_df.dropna(subset=["timestamp"])["timestamp"]
            .dt.strftime("%Y-%m")
            .value_counts()
            .idxmax()
        )

    quality_report = build_quality_report(df, normalized_df, month)
    subject, body = build_email(quality_report)
    xml_path = generate_report_xml(normalized_df, month, output_root=output_root)

    return {
        "month": month,
        "xml_path": str(xml_path),
        "quality_report": quality_report,
        "email_subject": subject,
        "email_body": body,
    }
