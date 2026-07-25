"""
Bank Alfalah Statement PDF Parser.

Parses Bank Alfalah 'Statement Of Account' PDFs into structured metadata
and transaction data. Uses word-level pdfplumber extraction to accurately
separate Debit/Credit/Balance columns.

Column layout (x0 coordinates):
    Date:       ~24
    Description: ~102
    Cheq/Inst#:  ~238
    Debit:       ~366
    Credit:      ~450
    Balance:     ~528
"""

import re
from dataclasses import dataclass, field
from typing import Optional

import pdfplumber


# -- Column boundary thresholds (Bank Alfalah specific) -----------------------
# These are midpoints between known column x0 positions.
# Date=24, Desc=102, Cheq=238, Debit=366, Credit=450, Balance=528

X_DATE_MAX = 80          # anything < 80 is Date column
X_DESC_MIN = 80
X_DESC_MAX = 220
X_CHEQ_MIN = 220
X_CHEQ_MAX = 340
X_DEBIT_MIN = 340
X_DEBIT_MAX = 430
X_CREDIT_MIN = 430
X_CREDIT_MAX = 510
X_BALANCE_MIN = 510

DATE_PATTERN = re.compile(r"^\d{2}-\d{2}-\d{4}$")
HEADER_Y_THRESHOLD = 90  # ignore words above this y (header/page info)


@dataclass
class Metadata:
    account_title: str = ""
    account_number: str = ""
    iban: str = ""
    registered_address: str = ""
    nature_of_account: str = ""
    currency: str = ""
    date_of_account_opened: str = ""
    registered_contact: str = ""
    branch: str = ""
    from_date: str = ""
    to_date: str = ""
    opening_balance: float = 0.0
    closing_balance: float = 0.0
    total_pages: int = 0


@dataclass
class Transaction:
    date: str = ""
    description: str = ""
    cheq_inst: str = ""
    debit: Optional[float] = None
    credit: Optional[float] = None
    balance: Optional[float] = None


def _parse_number(text: str) -> Optional[float]:
    """Parse a number string, stripping commas and spaces."""
    if not text:
        return None
    cleaned = text.strip().replace(",", "").replace(" ", "")
    if not cleaned:
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None


def _extract_metadata_from_page1(page) -> Metadata:
    """
    Extract account metadata from the first page of a Bank Alfalah statement.
    The metadata block sits above the transaction table header row.
    """
    meta = Metadata()
    text = page.extract_text() or ""
    lines = text.split("\n")

    # From Date / To Date from the page header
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
            # Remove trailing metadata fields that might be on same line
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
                meta.opening_balance = _parse_number(m.group(1)) or 0.0

    # Branch from first content line
    for line in lines:
        if "colony" in line.lower() or "branch" in line.lower():
            if "account" in line.lower():
                meta.branch = line.split("Account")[0].strip()
            else:
                meta.branch = line.strip()
            break

    # Fill address from continuation lines if needed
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
                # Stop at next labeled field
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


def _group_words_into_rows(words, y_tolerance=4):
    """
    Group words by their vertical position (top) into rows.
    Words within y_tolerance pixels of each other are on the same row.
    """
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
    """Classify a word into a column based on its x0 position."""
    x = word["x0"]
    if x < X_DATE_MAX:
        return "date"
    elif x < X_DESC_MAX:
        return "description"
    elif x < X_CHEQ_MAX:
        return "cheq"
    elif x < X_DEBIT_MAX:
        return "debit"
    elif x < X_CREDIT_MAX:
        return "credit"
    else:
        return "balance"


def _extract_row_data(row_words):
    """
    Extract column values from a group of words on the same row.
    Returns a dict with keys: date, description, cheq, debit, credit, balance.
    """
    cols = {
        "date": [],
        "description": [],
        "cheq": [],
        "debit": [],
        "credit": [],
        "balance": [],
    }
    for w in sorted(row_words, key=lambda w: w["x0"]):
        col = _classify_word(w)
        cols[col].append(w["text"])

    return {k: " ".join(v).strip() for k, v in cols.items()}


def _find_table_start_y(words) -> float:
    """
    Find the y-position of the transaction table header row ('Date Description...')
    so we can skip everything above it (page headers + metadata on page 1).
    Returns the y-position of the 'Opening Balance' or first date row,
    whichever comes first after the header.
    """
    header_y = HEADER_Y_THRESHOLD
    for w in words:
        # Look for the column header "Date" in the leftmost column
        if w["text"].strip() == "Date" and w["x0"] < X_DATE_MAX:
            header_y = w["top"]
            break
    return header_y


def _parse_transactions_from_pages(pdf) -> list[Transaction]:
    """
    Parse all transaction rows from every page of the PDF.
    Handles multi-line descriptions by accumulating lines until the next
    date-anchored row.
    """
    transactions = []
    current_txn = None

    for page in pdf.pages:
        words = page.extract_words(keep_blank_chars=True)
        # Find where the actual table starts on this page
        table_start_y = _find_table_start_y(words)
        # Filter out everything above the table header row
        content_words = [w for w in words if w["top"] > table_start_y + 2]
        rows = _group_words_into_rows(content_words)

        for row_words in rows:
            data = _extract_row_data(row_words)

            # Skip header rows repeated on each page
            if data.get("date", "").strip() == "Date":
                continue

            # Skip "Opening Balance" / "Closing Balance" label rows
            desc_text = data.get("description", "")
            if "opening balance" in desc_text.lower():
                continue
            if "closing balance" in desc_text.lower():
                continue

            # Check if this row starts a new transaction (has a date)
            has_date = bool(DATE_PATTERN.match(data.get("date", "").strip()))

            # Also handle rows with no date but with numeric values
            # (these are either continuation descriptions or standalone amount rows)
            has_amount = bool(
                data.get("debit", "").strip()
                or data.get("credit", "").strip()
                or data.get("balance", "").strip()
            )

            if has_date:
                # Save previous transaction
                if current_txn is not None:
                    transactions.append(current_txn)

                current_txn = Transaction(
                    date=data["date"].strip(),
                    description=data.get("description", "").strip(),
                    cheq_inst=data.get("cheq", "").strip(),
                    debit=_parse_number(data.get("debit", "")),
                    credit=_parse_number(data.get("credit", "")),
                    balance=_parse_number(data.get("balance", "")),
                )
            elif has_amount and not data.get("description", "").strip():
                # Row with only numbers, no description -- likely a
                # standalone amount row (like IBFT fee + transfer pair)
                if current_txn is not None:
                    transactions.append(current_txn)
                current_txn = Transaction(
                    date=current_txn.date if current_txn else "",
                    description="",
                    cheq_inst=data.get("cheq", "").strip(),
                    debit=_parse_number(data.get("debit", "")),
                    credit=_parse_number(data.get("credit", "")),
                    balance=_parse_number(data.get("balance", "")),
                )
            elif has_amount and data.get("description", "").strip():
                # New transaction without a date in the date column but
                # has description and amounts -- treat as new txn with
                # date carried from previous
                if current_txn is not None:
                    transactions.append(current_txn)
                current_txn = Transaction(
                    date=current_txn.date if current_txn else "",
                    description=data.get("description", "").strip(),
                    cheq_inst=data.get("cheq", "").strip(),
                    debit=_parse_number(data.get("debit", "")),
                    credit=_parse_number(data.get("credit", "")),
                    balance=_parse_number(data.get("balance", "")),
                )
            else:
                # Continuation line -- append description text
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

    # Don't forget the last transaction
    if current_txn is not None:
        transactions.append(current_txn)

    return transactions


def parse_statement(pdf_file) -> tuple[Metadata, list[Transaction]]:
    """
    Main entry point. Parse a Bank Alfalah PDF statement.

    Args:
        pdf_file: file-like object or path string to the PDF.

    Returns:
        Tuple of (Metadata, list[Transaction]).
    """
    with pdfplumber.open(pdf_file) as pdf:
        metadata = _extract_metadata_from_page1(pdf.pages[0])

        # Get closing balance from last page
        last_page = pdf.pages[-1]
        last_text = last_page.extract_text() or ""
        m = re.search(r"Closing Balance\s+([\d,]+\.?\d*)", last_text)
        if m:
            metadata.closing_balance = _parse_number(m.group(1)) or 0.0

        transactions = _parse_transactions_from_pages(pdf)

    return metadata, transactions
