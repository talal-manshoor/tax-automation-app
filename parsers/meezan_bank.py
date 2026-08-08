"""
Meezan Bank 'Account Statement' PDFs.

Date format: "DD Mon YYYY" (e.g. "26 Jun 2026"). Amounts prefixed with
"+/- PKR" (e.g. "+ PKR145,405.00"); Balance prefixed with plain "PKR".
Column x0s: Booking Date ~49, Description ~99-169, Credit ~282, Debit ~385,
Balance ~484.
"""

import re

import pdfplumber

from parsers.models import Metadata, Transaction
from parsers.utils import parse_prefixed_amount, group_words_into_rows, extract_row_columns

DATE_PATTERN = re.compile(r"^\d{1,2}\s+\w{3}\s+\d{4}$")

COLUMN_BOUNDARIES = [
    (95, "date"),
    (270, "description"),
    (380, "credit"),
    (470, "debit"),
    (None, "balance"),
]


def _extract_metadata_page1(page):
    meta = Metadata()
    text = page.extract_text() or ""
    lines = text.split("\n")

    for line in lines:
        if m := re.search(r"PK\d{2}MEZN\w+", line):
            meta.iban = m.group(0)

    for line in lines:
        if "(ASAAN AC)" in line or "(ASAAN" in line:
            meta.account_title = line.strip().split("05")[0].strip()
            break

    for i, line in enumerate(lines):
        if "Account Title" in line and "Account Number" in line:
            if i + 1 < len(lines):
                parts = lines[i + 1].split()
                for j, p in enumerate(parts):
                    if p.isdigit() and len(p) > 8:
                        meta.account_title = " ".join(parts[:j])
                        meta.account_number = p
                        break
        if "Pakistan Rupee" in line:
            meta.currency = "PKR"

    for line in lines:
        if "PKR" in line and "Opening" in line:
            if m := re.search(r"PKR([\d,.]+)", line):
                meta.opening_balance = float(m.group(1).replace(",", ""))
        if "PKR" in line and "Closing" in line:
            if m := re.search(r"PKR([\d,.]+)", line):
                meta.closing_balance = float(m.group(1).replace(",", ""))

    for line in lines:
        if "Pakistan Rupee" in line:
            dates = re.findall(r"\d{1,2}\s+\w{3}\s+\d{4}", line)
            if len(dates) >= 1:
                meta.from_date = dates[0]
            if len(dates) >= 2:
                meta.to_date = dates[1]
        if "Currency" in line and "From Date" in line:
            dates = re.findall(r"\d{1,2}\s+\w{3}\s+\d{4}", line)
            if dates:
                meta.from_date = dates[0] if len(dates) > 0 else ""
                meta.to_date = dates[1] if len(dates) > 1 else ""

    full = " ".join(lines)
    dates_found = re.findall(r"(\d{1,2}\s+\w{3}\s+\d{4})", full)
    if len(dates_found) >= 2 and not meta.from_date:
        meta.from_date = dates_found[0]
        meta.to_date = dates_found[1]

    for i, line in enumerate(lines):
        if "Opening Balance" in line:
            if m := re.search(r"PKR([\d,.]+)", line):
                meta.opening_balance = float(m.group(1).replace(",", ""))
            # Values often sit on the NEXT line: "PKR17.09 PKR2.80"
            if i + 1 < len(lines):
                pkr_vals = re.findall(r"PKR([\d,.]+)", lines[i + 1])
                if len(pkr_vals) >= 1 and not meta.opening_balance:
                    meta.opening_balance = float(pkr_vals[0].replace(",", ""))
                if len(pkr_vals) >= 2:
                    meta.closing_balance = float(pkr_vals[1].replace(",", ""))
        if "Closing Balance" in line:
            if m := re.search(r"PKR([\d,.]+)", line):
                meta.closing_balance = float(m.group(1).replace(",", ""))

    meta.nature_of_account = "Islamic Banking"
    meta.branch = "Meezan Bank"

    return meta


def _find_table_header_y(words):
    for w in words:
        if w["text"].strip() == "Booking":
            return w["top"]
    for w in words:
        if w["text"].strip() == "Description" and w["x0"] > 100:
            return w["top"]
    return 270


def parse_statement(pdf_file):
    with pdfplumber.open(pdf_file) as pdf:
        metadata = _extract_metadata_page1(pdf.pages[0])
        metadata.total_pages = len(pdf.pages)

        transactions = []
        current_txn = None

        for page in pdf.pages:
            words = page.extract_words(keep_blank_chars=True)
            header_y = _find_table_header_y(words)
            content_words = [w for w in words if w["top"] > header_y + 5]

            page_height = page.height
            content_words = [w for w in content_words if w["top"] < page_height - 40]

            rows = group_words_into_rows(content_words, y_tolerance=6)

            for row_words in rows:
                data = extract_row_columns(row_words, COLUMN_BOUNDARIES)
                date_str = data.get("date", "")
                desc_str = data.get("description", "")
                credit_str = data.get("credit", "")
                debit_str = data.get("debit", "")
                balance_str = data.get("balance", "")

                if "Booking" in date_str or "Date" in date_str:
                    continue

                has_date = bool(DATE_PATTERN.match(date_str))
                has_amount = bool(credit_str or debit_str or balance_str)

                if has_date and has_amount:
                    if current_txn is not None:
                        transactions.append(current_txn)
                    current_txn = Transaction(
                        date=date_str,
                        description=desc_str,
                        cheq_inst="",
                        debit=parse_prefixed_amount(debit_str),
                        credit=parse_prefixed_amount(credit_str),
                        balance=parse_prefixed_amount(balance_str),
                    )
                elif has_date and desc_str and not has_amount:
                    if current_txn is not None:
                        transactions.append(current_txn)
                    current_txn = Transaction(date=date_str, description=desc_str)
                else:
                    # Continuation line
                    if current_txn is not None:
                        if desc_str:
                            current_txn.description += " " + desc_str
                        if credit_str and current_txn.credit is None:
                            current_txn.credit = parse_prefixed_amount(credit_str)
                        if debit_str and current_txn.debit is None:
                            current_txn.debit = parse_prefixed_amount(debit_str)
                        if balance_str and current_txn.balance is None:
                            current_txn.balance = parse_prefixed_amount(balance_str)

        if current_txn is not None:
            transactions.append(current_txn)

    return metadata, transactions