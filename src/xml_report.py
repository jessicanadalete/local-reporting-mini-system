# =========================================================
# XML generation
# =========================================================

# Import libraries
import pandas as pd
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path


# Function to generate XML report
def generate_report_xml(normalized_df, month, output_root="outputs"):
    generated_at = (
        datetime.now(timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )

    root = ET.Element(
        "TransactionsReport",
        attrib={"month": month, "generated_at": generated_at},
    )

    # month filter only if not ALL
    if month == "all_months":
        df_out = normalized_df.copy()  # include all rows (even with missing timestamp)
    else:
        df_out = normalized_df.dropna(subset=["timestamp"]).copy()
        df_out = df_out[df_out["timestamp"].dt.strftime("%Y-%m") == month].copy()

    for _, r in df_out.iterrows():
        tx_id = r.get("transaction_code")
        if pd.isna(tx_id) or str(tx_id).strip() == "":
            continue  # cannot write XML without an id

        tx_el = ET.SubElement(root, "Transaction", attrib={"id": str(tx_id)})

        # Status
        status = r.get("status")
        ET.SubElement(tx_el, "Status").text = "" if pd.isna(status) else str(status)

        # Date (empty if missing/invalid)
        ts = r.get("timestamp")
        if ts is None or pd.isna(ts):
            ET.SubElement(tx_el, "Date").text = ""
        else:
            ET.SubElement(tx_el, "Date").text = ts.strftime("%Y-%m-%d")

        # Amount
        amt = r.get("amount_brl")
        amt_el = ET.SubElement(tx_el, "Amount", attrib={"currency": "BRL"})
        if amt is None or pd.isna(amt):
            amt_el.text = ""
        else:
            amt_el.text = f"{abs(amt):.2f}"

        # Type
        tx_type = "DEBIT"
        if amt is not None and not pd.isna(amt) and amt < 0:
            tx_type = "CREDIT"
        ET.SubElement(tx_el, "Type").text = tx_type

        # MerchantId (only if valid CNPJ digits exist in normalized_df["cnpj"])
        merchant = r.get("cnpj")
        ET.SubElement(tx_el, "MerchantId").text = "" if not merchant else str(merchant)

        ET.SubElement(tx_el, "Network").text = "1"
        ET.SubElement(tx_el, "Category").text = tx_type

    folder = month.replace("-", "") if month != "all_months" else "all_months"
    output_dir = Path(output_root) / folder
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / "report.xml"

    tree = ET.ElementTree(root)
    ET.indent(tree, space="  ", level=0)
    tree.write(output_path, encoding="utf-8", xml_declaration=True)
    return output_path
