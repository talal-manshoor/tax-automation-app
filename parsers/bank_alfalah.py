"""
Bank Alfalah 'Statement Of Account' PDFs.
Column x0s: Date ~24, Description ~102, Cheq/Inst# ~238, Debit ~366, Credit ~450, Balance ~528
"""

import re

import pdfplumber

from parsers.models import Metadata, Transaction
from parsers.utils import parse_number, group_words_into_rows, extract_row_columns

DATE_PATTERN = re.compile(r"^\d{2}-\d{2}-\d{4}$")
HEADER_Y_THRESHOLD = 90

COLUMN_BOUNDARIES = [
    (80, "date"),
    (220, "description"),
    (340, "cheq"),
    (430, "debit"),
    (510, "credit"),
    (None, "balance"),
]


def _extract_metadata_from_page1(page) -> Metadata:
    meta = Metadata()
    text = page.extract_text() or ""
    lines = text.split("\n")

    for line in lines[:5]:
        m = re.search(r"From Date:\s*(\d{8})", line)
        if m:
            raw = m.group(1)
            meta.from_date = f"{raw[:4]}-{raw[4:6]}-{raw[6:]}"
        m = re.search(r"To Date:\s*(\d{8})", line)
        if m:
            raw = m.group(1)
            meta.to_date = f"{raw[:4]}-{raw[4:6]}-{raw[6:]}"
        m = re.search(r"Page \d+ of (\d+)", line)
        if m:
            meta.total_pages = int(m.group(1))

    for line in lines:
        low = line.lower()

        if "title of account" in low:
            parts = line.split("IBAN")
            if len(parts) >= 2:
                meta.account_title = parts[0].replace("Title Of Account", "").strip()
                meta.iban = parts[1].strip()
            else:
                meta.account_title = line.replace("Title Of Account", "").strip()

        if "account #" in low or "account#" in low:
            m = re.search(r"Account\s*#\s*(\d+)", line)
            if m:
                meta.account_number = m.group(1)

        if "registered address" in low:
            meta.registered_address = line.replace("Registered Address", "").strip()
            for tag in ["Nature of Account", "Currency"]:
                idx = meta.registered_address.find(tag)
                if idx > 0:
                    meta.registered_address = meta.registered_address[:idx].strip()

        if "nature of account" in low:
            m = re.search(r"Nature of Account\s+(\S+)", line)
            if m:
                meta.nature_of_account = m.group(1)

        if "currency" in low and "pkr" in low:
            m = re.search(r"Currency\s+(\S+)", line)
            if m:
                meta.currency = m.group(1)

        if "date of account opened" in low:
            m = re.search(r"Date Of Account Opened\s+(\S+)", line)
            if m:
                meta.date_of_account_opened = m.group(1)

        if "registered contact" in low:
            m = re.search(r"Registered Contact No\s+(\S+)", line)
            if m:
                meta.registered_contact = m.group(1)

        if "opening balance" in low:
            m = re.search(r"Opening Balance\s+([\d,]+\.?\d*)", line)
            if m:
                meta.opening_balance = parse_number(m.group(1)) or 0.0

    for line in lines:
        if "colony" in line.lower() or "branch" in line.lower():
            if "account" in line.lower():
                meta.branch = line.split("Account")[0].strip()
            else:
                meta.branch = line.strip()
            break

    if meta.registered_address:
        started = False
        addr_lines = []
        for line in lines:
            if "registered address" in line.lower():
                started = True
                part = line.replace("Registered Address", "").strip()
                for tag in ["Nature of Account", "Currency", "IBAN"]:
                    idx = part.find(tag)
                    if idx > 0:
                        part = part[:idx].strip()
                addr_lines.append(part)
                continue
            if started:
                if any(k in line.lower() for k in [
                    "currency", "date of account", "registered contact",
                    "date ", "description"
                ]):
                    break
                stripped = line.strip()
                if stripped and not stripped.startswith("Account"):
                    addr_lines.append(stripped)
        if addr_lines:
            meta.registered_address = " ".join(addr_lines)

    return meta


def _find_table_start_y(words) -> float:
    header_y = HEADER_Y_THRESHOLD
    for w in words:
        if w["text"].strip() == "Date" and w["x0"] < 80:
            header_y = w["top"]
            break
    return header_y


def _parse_transactions_from_pages(pdf) -> list[Transaction]:
    transactions = []
    current_txn = None

    for page in pdf.pages:
        words = page.extract_words(keep_blank_chars=True)
        table_start_y = _find_table_start_y(words)
        content_words = [w for w in words if w["top"] > table_start_y + 2]
        rows = group_words_into_rows(content_words)

        for row_words in rows:
            data = extract_row_columns(row_words, COLUMN_BOUNDARIES)

            if data.get("date", "").strip() == "Date":
                continue

            desc_text = data.get("description", "")
            if "opening balance" in desc_text.lower():
                continue
            if "closing balance" in desc_text.lower():
                continue

            has_date = bool(DATE_PATTERN.match(data.get("date", "").strip()))
            has_amount = bool(
                data.get("debit", "").strip()
                or data.get("credit", "").strip()
                or data.get("balance", "").strip()
            )

            if has_date:
                if current_txn is not None:
                    transactions.append(current_txn)
                current_txn = Transaction(
                    date=data["date"].strip(),
                    description=data.get("description", "").strip(),
                    cheq_inst=data.get("cheq", "").strip(),
                    debit=parse_number(data.get("debit", "")),
                    credit=parse_number(data.get("credit", "")),
                    balance=parse_number(data.get("balance", "")),
                )
            elif has_amount and not data.get("description", "").strip():
                # Standalone amount row (e.g. IBFT fee + transfer pair)
                if current_txn is not None:
                    transactions.append(current_txn)
                current_txn = Transaction(
                    date=current_txn.date if current_txn else "",
                    description="",
                    cheq_inst=data.get("cheq", "").strip(),
                    debit=parse_number(data.get("debit", "")),
                    credit=parse_number(data.get("credit", "")),
                    balance=parse_number(data.get("balance", "")),
                )
            elif has_amount and data.get("description", "").strip():
                if current_txn is not None:
                    transactions.append(current_txn)
                current_txn = Transaction(
                    date=current_txn.date if current_txn else "",
                    description=data.get("description", "").strip(),
                    cheq_inst=data.get("cheq", "").strip(),
                    debit=parse_number(data.get("debit", "")),
                    credit=parse_number(data.get("credit", "")),
                    balance=parse_number(data.get("balance", "")),
                )
            else:
                # Continuation line
                if current_txn is not None:
                    extra_desc = data.get("description", "").strip()
                    extra_cheq = data.get("cheq", "").strip()
                    if extra_desc:
                        current_txn.description += " " + extra_desc
                    if extra_cheq:
                        if current_txn.cheq_inst:
                            current_txn.cheq_inst += " " + extra_cheq
                        else:
                            current_txn.cheq_inst = extra_cheq

    if current_txn is not None:
        transactions.append(current_txn)

    return transactions


def parse_statement(pdf_file) -> tuple[Metadata, list[Transaction]]:
    with pdfplumber.open(pdf_file) as pdf:
        metadata = _extract_metadata_from_page1(pdf.pages[0])

        last_text = pdf.pages[-1].extract_text() or ""
        m = re.search(r"Closing Balance\s+([\d,]+\.?\d*)", last_text)
        if m:
            metadata.closing_balance = parse_number(m.group(1)) or 0.0

        transactions = _parse_transactions_from_pages(pdf)

    return metadata, transactions