"""
UBL Bank Statement PDF Parser.

UBL 'Account Statement' PDFs use:
  - Date format: "DD-Mon-YYYY" (e.g. "03-Jul-2026")
  - Amounts as plain numbers, "0" means no value
  - Columns: DATE, PARTICULARS, INST. NO., DEBIT, CREDIT, BALANCE
  - Opening Balance row marked with "** Opening Balance"
  - Footer with bank social media info to skip

Column layout (x0 coords):
    DATE:        ~34
    PARTICULARS: ~87
    INST. NO.:   ~250 (rarely used)
    DEBIT:       ~309
    CREDIT:      ~389
    BALANCE:     ~485
"""

import re
from parsers.bank_alfalah import Metadata, Transaction

X_DATE_MAX = 80
X_DESC_MAX = 290
X_DEBIT_MIN = 290
X_DEBIT_MAX = 370
X_CREDIT_MIN = 370
X_CREDIT_MAX = 460
X_BALANCE_MIN = 460

DATE_PATTERN = re.compile(r"^\d{2}-\w{3}-\d{4}$")


def _parse_number(text):
    if not text:
        return None
    cleaned = text.strip().replace(",", "")
    if not cleaned or cleaned == "0":
        return None
    try:
        val = float(cleaned)
        return val if val != 0 else None
    except ValueError:
        return None


def _group_words_into_rows(words, y_tolerance=5):
    if not words:
        return []
    sorted_words = sorted(words, key=lambda w: (w["top"], w["x0"]))
    rows = []
    current_row = [sorted_words[0]]
    current_y = sorted_words[0]["top"]
    for w in sorted_words[1:]:
        if abs(w["top"] - current_y) <= y_tolerance:
            current_row.append(w)
        else:
            rows.append(current_row)
            current_row = [w]
            current_y = w["top"]
    if current_row:
        rows.append(current_row)
    return rows


def _classify_word(word):
    x = word["x0"]
    if x < X_DATE_MAX:
        return "date"
    elif x < X_DESC_MAX:
        return "description"
    elif x < X_DEBIT_MAX:
        return "debit"
    elif x < X_CREDIT_MAX:
        return "credit"
    else:
        return "balance"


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

    # Account title: usually first large text after header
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

    # Address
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
    import pdfplumber

    with pdfplumber.open(pdf_file) as pdf:
        metadata = _extract_metadata(pdf)
        metadata.total_pages = len(pdf.pages)

        transactions = []
        current_txn = None
        opening_found = False

        for page in pdf.pages:
            words = page.extract_words(keep_blank_chars=True)

            # Find table header position
            header_y = 300
            for w in words:
                if w["text"].strip() == "DATE" and w["x0"] < 50:
                    header_y = w["top"]
                    break

            # Filter: below header, above footer
            content_words = [
                w for w in words
                if w["top"] > header_y + 5
                and "ubldigital" not in w["text"].lower()
                and "schedule" not in w["text"].lower()
                and "www." not in w["text"].lower()
                and "111-825" not in w["text"]
                and "UBLUnited" not in w["text"]
                and "United-Bank" not in w["text"]
            ]

            # Filter by y -- stop before footer area
            if content_words:
                # Footer usually starts around y=750+
                content_words = [w for w in content_words if w["top"] < 740]

            rows = _group_words_into_rows(content_words)

            for row_words in rows:
                cols = {
                    "date": [], "description": [],
                    "debit": [], "credit": [], "balance": [],
                }
                for w in sorted(row_words, key=lambda w: w["x0"]):
                    col = _classify_word(w)
                    cols[col].append(w["text"])

                date_str = " ".join(cols["date"]).strip()
                desc_str = " ".join(cols["description"]).strip()
                debit_str = " ".join(cols["debit"]).strip()
                credit_str = " ".join(cols["credit"]).strip()
                balance_str = " ".join(cols["balance"]).strip()

                if date_str == "DATE":
                    continue

                has_date = bool(DATE_PATTERN.match(date_str))

                # Handle Opening Balance
                if "Opening Balance" in desc_str:
                    metadata.opening_balance = _parse_number(balance_str) or 0.0
                    opening_found = True
                    continue

                has_amount = bool(
                    _parse_number(debit_str) is not None
                    or _parse_number(credit_str) is not None
                    or _parse_number(balance_str) is not None
                )

                if has_date and has_amount:
                    if current_txn is not None:
                        transactions.append(current_txn)

                    current_txn = Transaction(
                        date=date_str,
                        description=desc_str,
                        cheq_inst="",
                        debit=_parse_number(debit_str),
                        credit=_parse_number(credit_str),
                        balance=_parse_number(balance_str),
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
