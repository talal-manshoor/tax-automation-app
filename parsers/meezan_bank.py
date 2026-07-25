"""
Meezan Bank Statement PDF Parser.

Meezan Bank 'Account Statement' PDFs use:
  - Date format: "DD Mon YYYY" (e.g. "26 Jun 2026")
  - Amounts prefixed with "+/- PKR" (e.g. "+ PKR145,405.00", "- PKR17.00")
  - Balance prefixed with "PKR" (e.g. "PKR145,405.09")
  - Column headers: Booking Date, Description, Credit, Debit, Available Balance

Column layout (x0 coords):
    Booking Date: ~49
    Description:  ~99-169
    Credit:       ~282  (+ PKRxxx)
    Debit:        ~385  (- PKRxxx)
    Balance:      ~484  (PKRxxx)
"""

import re
from parsers.bank_alfalah import Metadata, Transaction

# Column boundaries
X_DATE_MAX = 95
X_DESC_MIN = 95
X_DESC_MAX = 270
X_CREDIT_MIN = 270
X_CREDIT_MAX = 380
X_DEBIT_MIN = 370
X_DEBIT_MAX = 470
X_BALANCE_MIN = 470

DATE_PATTERN = re.compile(r"^\d{1,2}\s+\w{3}\s+\d{4}$")
HEADER_TEXTS = {"Booking", "Date", "Description", "Credit", "Debit", "Available", "Balance"}
PKR_PATTERN = re.compile(r"[+-]?\s*PKR\s*([\d,]+\.?\d*)")


def _parse_pkr_amount(text):
    """Parse a PKR amount like '+ PKR145,405.00' or '- PKR17.00' or 'PKR0.09'."""
    if not text:
        return None
    m = PKR_PATTERN.search(text)
    if m:
        try:
            return float(m.group(1).replace(",", ""))
        except ValueError:
            return None
    return None


def _group_words_into_rows(words, y_tolerance=6):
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
    elif x < X_CREDIT_MAX:
        return "credit"
    elif x < X_DEBIT_MAX:
        return "debit"
    else:
        return "balance"


def _extract_metadata_page1(page):
    meta = Metadata()
    text = page.extract_text() or ""
    lines = text.split("\n")

    for line in lines:
        if "Account Title" in line:
            continue
        if "Account Number" in line:
            continue

    # Parse using known structure
    for line in lines:
        if "ASAAN" in line or ("AC)" in line and "05" in line):
            parts = line.strip().split()
            # Try to find account number
            for p in parts:
                if p.isdigit() and len(p) > 8:
                    meta.account_number = p
                    break

    # Use regex for specific fields
    for line in lines:
        if m := re.search(r"PK\d{2}MEZN\w+", line):
            meta.iban = m.group(0)

    # Extract account title from text
    for line in lines:
        if "(ASAAN AC)" in line or "(ASAAN" in line:
            meta.account_title = line.strip().split("05")[0].strip()
            break

    # Re-parse cleanly from full text
    all_text = text
    if m := re.search(r"Account Title.*?Account Number", all_text, re.DOTALL):
        pass

    # Simpler: parse line by line
    for i, line in enumerate(lines):
        if "Account Title" in line and "Account Number" in line:
            if i + 1 < len(lines):
                next_line = lines[i + 1]
                parts = next_line.split()
                # Find where account number starts (long digit string)
                for j, p in enumerate(parts):
                    if p.isdigit() and len(p) > 8:
                        meta.account_title = " ".join(parts[:j])
                        meta.account_number = p
                        break

        if "Pakistan Rupee" in line:
            meta.currency = "PKR"

        if "From Date" in line:
            pass

        if m := re.search(r"From Date\s*$", line):
            pass

        if m := re.search(r"Opening Balance", line):
            pass

    # Extract dates and balances from structured lines
    for line in lines:
        if "PKR" in line and "Opening" in line:
            m = re.search(r"PKR([\d,.]+)", line)
            if m:
                meta.opening_balance = float(m.group(1).replace(",", ""))

        if "PKR" in line and "Closing" in line:
            m = re.search(r"PKR([\d,.]+)", line)
            if m:
                meta.closing_balance = float(m.group(1).replace(",", ""))

    # Get from/to dates
    for line in lines:
        if "25 Jun 2026" in line or "From Date" in line.replace("\n", " "):
            pass

    # Parse the structured metadata block
    for i, line in enumerate(lines):
        if "Pakistan Rupee" in line:
            # Next tokens should have dates
            parts = line.split()
            # Find date patterns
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

    # Second attempt: look at all lines for dates near "From Date" / "To Date"
    full = " ".join(lines)
    dates_found = re.findall(r"(\d{1,2}\s+\w{3}\s+\d{4})", full)
    if len(dates_found) >= 2 and not meta.from_date:
        meta.from_date = dates_found[0]
        meta.to_date = dates_found[1]

    # Opening/Closing from labeled lines
    for i, line in enumerate(lines):
        if "Opening Balance" in line:
            # Check this line and next line for PKR values
            m = re.search(r"PKR([\d,.]+)", line)
            if m:
                meta.opening_balance = float(m.group(1).replace(",", ""))
            # Often the values are on the NEXT line: "PKR17.09 PKR2.80"
            if i + 1 < len(lines):
                next_line = lines[i + 1]
                pkr_vals = re.findall(r"PKR([\d,.]+)", next_line)
                if len(pkr_vals) >= 1 and not meta.opening_balance:
                    meta.opening_balance = float(pkr_vals[0].replace(",", ""))
                if len(pkr_vals) >= 2:
                    meta.closing_balance = float(pkr_vals[1].replace(",", ""))
        if "Closing Balance" in line:
            m = re.search(r"PKR([\d,.]+)", line)
            if m:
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
    import pdfplumber

    with pdfplumber.open(pdf_file) as pdf:
        metadata = _extract_metadata_page1(pdf.pages[0])
        metadata.total_pages = len(pdf.pages)

        transactions = []
        current_txn = None

        for page in pdf.pages:
            words = page.extract_words(keep_blank_chars=True)
            header_y = _find_table_header_y(words)
            content_words = [w for w in words if w["top"] > header_y + 5]

            # Filter out page footer (page number + timestamp)
            page_height = page.height
            content_words = [w for w in content_words if w["top"] < page_height - 40]

            rows = _group_words_into_rows(content_words)

            for row_words in rows:
                cols = {
                    "date": [], "description": [], "credit": [],
                    "debit": [], "balance": [],
                }
                for w in sorted(row_words, key=lambda w: w["x0"]):
                    col = _classify_word(w)
                    cols[col].append(w["text"])

                date_str = " ".join(cols["date"]).strip()
                desc_str = " ".join(cols["description"]).strip()
                credit_str = " ".join(cols["credit"]).strip()
                debit_str = " ".join(cols["debit"]).strip()
                balance_str = " ".join(cols["balance"]).strip()

                # Skip header rows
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
                        debit=_parse_pkr_amount(debit_str),
                        credit=_parse_pkr_amount(credit_str),
                        balance=_parse_pkr_amount(balance_str),
                    )
                elif has_date and desc_str and not has_amount:
                    # Date + description but no amounts (shouldn't happen often)
                    if current_txn is not None:
                        transactions.append(current_txn)
                    current_txn = Transaction(date=date_str, description=desc_str)
                else:
                    # Continuation line
                    if current_txn is not None:
                        if desc_str:
                            current_txn.description += " " + desc_str
                        # Sometimes amounts appear on continuation
                        if credit_str and current_txn.credit is None:
                            current_txn.credit = _parse_pkr_amount(credit_str)
                        if debit_str and current_txn.debit is None:
                            current_txn.debit = _parse_pkr_amount(debit_str)
                        if balance_str and current_txn.balance is None:
                            current_txn.balance = _parse_pkr_amount(balance_str)

        if current_txn is not None:
            transactions.append(current_txn)

    return metadata, transactions
