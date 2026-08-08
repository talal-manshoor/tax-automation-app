"""
UBL Bank 'Account Statement' PDFs.

Date format: "DD-Mon-YYYY" (e.g. "03-Jul-2026"). Amounts as plain numbers,
"0" means no value. Opening Balance row marked with "** Opening Balance".
Column x0s: DATE ~34, PARTICULARS ~87, INST. NO. ~250, DEBIT ~309, CREDIT ~389,
BALANCE ~485.
"""

import re

import pdfplumber

from parsers.models import Metadata, Transaction
from parsers.utils import parse_number, group_words_into_rows, extract_row_columns

DATE_PATTERN = re.compile(r"^\d{2}-\w{3}-\d{4}$")

COLUMN_BOUNDARIES = [
    (80, "date"),
    (290, "description"),
    (370, "debit"),
    (460, "credit"),
    (None, "balance"),
]

FOOTER_EXCLUDE_TOKENS = ("ubldigital", "schedule", "www.", "111-825", "UBLUnited", "United-Bank")


def _extract_metadata(pdf):
    meta = Metadata()
    page = pdf.pages[0]
    text = page.extract_text() or ""
    lines = text.split("\n")

    for line in lines:
        if m := re.search(r"Account Number:\s*([\d-]+)", line):
            meta.account_number = m.group(1)

        if m := re.search(r"(\d{2}-\w{3}-\d{4})\s*-\s*(\d{2}-\w{3}-\d{4})", line):
            meta.from_date = m.group(1)
            meta.to_date = m.group(2)

        if m := re.search(r"Page \d+ of (\d+)", line):
            meta.total_pages = int(m.group(1))

        if m := re.search(r"Balance:\s*PKR\s*([\d,.]+)", line):
            meta.closing_balance = float(m.group(1).replace(",", ""))

        if "IBAN" in line:
            if m := re.search(r"PK\w+", line):
                meta.iban = m.group(0)

        if m := re.search(r"Account type:\s*(.+)", line):
            meta.nature_of_account = m.group(1).strip()

        if m := re.search(r"Currency:\s*(\w+)", line):
            meta.currency = m.group(1)

        if m := re.search(r"Branch:\s*(.+)", line):
            meta.branch = m.group(1).strip()

        if m := re.search(r"Reg\. Cell No:\s*(\S+)", line):
            meta.registered_contact = m.group(1)

    for line in lines:
        stripped = line.strip()
        if stripped and not any(k in stripped for k in [
            "Account", "Printed", "Statement", "Balance", "As of",
            "Currency", "Reg.", "IBAN", "CIF", "Branch", "House",
            "Rawalpindi", "Activity", "Page"
        ]):
            if len(stripped) > 3 and not stripped[0].isdigit():
                meta.account_title = stripped
                break

    addr_lines = []
    capture = False
    for line in lines:
        if meta.account_title and meta.account_title in line:
            capture = True
            continue
        if capture:
            if any(k in line for k in ["Balance:", "As of:", "Account type"]):
                break
            if line.strip():
                addr_lines.append(line.strip())
    meta.registered_address = " ".join(addr_lines)

    return meta


def parse_statement(pdf_file):
    with pdfplumber.open(pdf_file) as pdf:
        metadata = _extract_metadata(pdf)
        metadata.total_pages = len(pdf.pages)

        transactions = []
        current_txn = None

        for page in pdf.pages:
            words = page.extract_words(keep_blank_chars=True)

            header_y = 300
            for w in words:
                if w["text"].strip() == "DATE" and w["x0"] < 50:
                    header_y = w["top"]
                    break

            content_words = [
                w for w in words
                if w["top"] > header_y + 5
                and not any(tok.lower() in w["text"].lower() for tok in FOOTER_EXCLUDE_TOKENS)
            ]
            content_words = [w for w in content_words if w["top"] < 740]

            rows = group_words_into_rows(content_words, y_tolerance=5)

            for row_words in rows:
                data = extract_row_columns(row_words, COLUMN_BOUNDARIES)
                date_str = data.get("date", "")
                desc_str = data.get("description", "")
                debit_str = data.get("debit", "")
                credit_str = data.get("credit", "")
                balance_str = data.get("balance", "")

                if date_str == "DATE":
                    continue

                has_date = bool(DATE_PATTERN.match(date_str))

                if "Opening Balance" in desc_str:
                    metadata.opening_balance = parse_number(balance_str, zero_as_none=True) or 0.0
                    continue

                has_amount = bool(
                    parse_number(debit_str, zero_as_none=True) is not None
                    or parse_number(credit_str, zero_as_none=True) is not None
                    or parse_number(balance_str, zero_as_none=True) is not None
                )

                if has_date and has_amount:
                    if current_txn is not None:
                        transactions.append(current_txn)
                    current_txn = Transaction(
                        date=date_str,
                        description=desc_str,
                        cheq_inst="",
                        debit=parse_number(debit_str, zero_as_none=True),
                        credit=parse_number(credit_str, zero_as_none=True),
                        balance=parse_number(balance_str, zero_as_none=True),
                    )
                elif has_date and desc_str:
                    if current_txn is not None:
                        transactions.append(current_txn)
                    current_txn = Transaction(date=date_str, description=desc_str)
                else:
                    if current_txn is not None and desc_str:
                        current_txn.description += " " + desc_str

        if current_txn is not None:
            transactions.append(current_txn)

    return metadata, transactions