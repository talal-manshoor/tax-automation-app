"""
Parser for Askari Bank "iNet Account Statement" PDFs.

Layout notes (as of the July 2026 statement format):
  - Metadata (account number/title, opening/closing balance, from/to date,
    branch) is printed as plain "Label: value" lines on page 1.
  - The transaction table has 7 columns: Date, Value Date, Instrument No.,
    Particulars, Debit, Credit, Balance. Only one of Debit/Credit is filled
    per row. Long "Particulars" text wraps onto a second (indented) line
    with no leading date -- these continuation lines are stitched back
    onto the previous transaction's description.
  - Because Debit and Credit share similar-looking numbers, we can't tell
    them apart from text alone -- we use each amount's x-position (column)
    on the page to classify it correctly.

Uses the same shared `Metadata` / `Transaction` dataclasses as the other
bank parsers (see parsers/bank_alfalah.py) so every parser in this project
returns identical, interchangeable objects.
"""

import re
from collections import defaultdict

import pdfplumber

from parsers.bank_alfalah import Metadata, Transaction

DATE_TOKEN = re.compile(r'^\d{1,2}$')
MONTH_TOKEN = re.compile(r'^[A-Za-z]{3}$')
YEAR_TOKEN = re.compile(r'^\d{4}$')
NUM_TOKEN = re.compile(r'^[\d,]+\.\d{2}$')

# Approximate right-edge (x1) of each numeric column header, used to decide
# whether an amount belongs in the Debit or Credit column. Recompute these
# if a differently-formatted Askari statement doesn't parse correctly.
DEBIT_X1 = 580.0
CREDIT_X1 = 670.0
PARTICULARS_X0_MIN = 280.0   # Particulars column starts around x=286-300
AMOUNT_X0_MIN = 500.0        # Debit/Credit/Balance columns start around x=500+

SKIP_FIRST_WORDS = ("Page", "Transaction", "Note:")


def _parse_number(text):
    if not text:
        return None
    cleaned = text.strip().replace(",", "")
    if not cleaned:
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None


def _group_lines(words, tol=2.0):
    """Group extracted words into visual text lines using their vertical
    position ('top'), tolerating small sub-pixel differences."""
    lines = defaultdict(list)
    for w in words:
        key = round(w["top"] / tol) * tol
        lines[key].append(w)
    return [sorted(lines[k], key=lambda w: w["x0"]) for k in sorted(lines.keys())]


def _is_transaction_start(row):
    """A new transaction row begins with two dates: Date, Value Date."""
    return (
        len(row) >= 6
        and DATE_TOKEN.match(row[0]["text"])
        and MONTH_TOKEN.match(row[1]["text"])
        and YEAR_TOKEN.match(row[2]["text"])
        and DATE_TOKEN.match(row[3]["text"])
        and MONTH_TOKEN.match(row[4]["text"])
        and YEAR_TOKEN.match(row[5]["text"])
    )


def _extract_metadata(first_page_text, total_pages):
    def find(pattern, text=first_page_text):
        m = re.search(pattern, text)
        return m.group(1).strip() if m else None

    meta = Metadata()
    meta.account_number = find(r"Account Number:\s*([^\n]+)") or ""
    meta.account_title = find(r"Account Title:\s*([^\n]+)") or ""
    meta.branch = find(r"\n([^\n]*Branch[^\n]*)\n") or ""
    meta.opening_balance = _parse_number(find(r"Opening Balance:\s*([\d,]+\.\d{2})")) or 0.0
    meta.closing_balance = _parse_number(find(r"Closing Balance:\s*([\d,]+\.\d{2})")) or 0.0
    meta.from_date = find(r"From Date:\s*([\d\-A-Z]+)") or ""
    meta.to_date = find(r"To Date:\s*([\d\-A-Z]+)") or ""
    meta.currency = "PKR"
    meta.total_pages = total_pages
    return meta


def parse_statement(pdf_file):
    with pdfplumber.open(pdf_file) as pdf:
        first_page_text = pdf.pages[0].extract_text() or ""
        metadata = _extract_metadata(first_page_text, len(pdf.pages))

        transactions = []
        current = None

        for page in pdf.pages:
            rows = _group_lines(page.extract_words())
            for row in rows:
                texts = [w["text"] for w in row]
                if texts[:3] == ["Date", "Value", "Date"] or texts[0] in SKIP_FIRST_WORDS:
                    continue

                if _is_transaction_start(row):
                    date_str = f"{row[0]['text']} {row[1]['text']} {row[2]['text']}"

                    amount_idx = [
                        i for i, w in enumerate(row)
                        if w["x0"] > AMOUNT_X0_MIN and NUM_TOKEN.match(w["text"])
                    ]

                    amt_tok = bal_tok = None
                    mid_tokens = row[6:]
                    if len(amount_idx) >= 2:
                        amt_i, bal_i = amount_idx[-2], amount_idx[-1]
                        amt_tok, bal_tok = row[amt_i], row[bal_i]
                        mid_tokens = row[6:amt_i]

                    instrument_tokens = [w["text"] for w in mid_tokens if w["x0"] < PARTICULARS_X0_MIN]
                    particulars_tokens = [w["text"] for w in mid_tokens if w["x0"] >= PARTICULARS_X0_MIN]

                    debit = credit = None
                    if amt_tok is not None:
                        amt_val = _parse_number(amt_tok["text"])
                        if abs(amt_tok["x1"] - DEBIT_X1) <= abs(amt_tok["x1"] - CREDIT_X1):
                            debit = amt_val
                        else:
                            credit = amt_val
                    balance = _parse_number(bal_tok["text"]) if bal_tok is not None else None

                    current = Transaction(
                        date=date_str,
                        description=" ".join(particulars_tokens),
                        cheq_inst=" ".join(instrument_tokens) or "",
                        debit=debit,
                        credit=credit,
                        balance=balance,
                    )
                    transactions.append(current)
                else:
                    # Wrapped continuation of the previous row's Particulars text
                    if current is not None and texts:
                        current.description = (current.description + " " + " ".join(texts)).strip()

    # Always return a real list, even if the table couldn't be found --
    # never return None here, or callers doing `sum(t.debit for t in txns)`
    # will crash with "NoneType is not iterable".
    return metadata, transactions