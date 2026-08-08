"""
Askari Bank 'iNet Account Statement' PDFs.

7 columns: Date, Value Date, Instrument No., Particulars, Debit, Credit, Balance.
Only one of Debit/Credit is filled per row; classified by x-position since the
numbers alone are ambiguous. Long Particulars text wraps onto an indented
continuation line with no leading date.
"""

import re

import pdfplumber

from parsers.models import Metadata, Transaction
from parsers.utils import parse_number, find_first, group_words_binned

DATE_TOKEN = re.compile(r'^\d{1,2}$')
MONTH_TOKEN = re.compile(r'^[A-Za-z]{3}$')
YEAR_TOKEN = re.compile(r'^\d{4}$')
NUM_TOKEN = re.compile(r'^[\d,]+\.\d{2}$')

# Approximate right-edge (x1) of each numeric column header, used to decide
# whether an amount belongs in Debit or Credit. Recompute if a differently
# formatted Askari statement doesn't parse correctly.
DEBIT_X1 = 580.0
CREDIT_X1 = 670.0
PARTICULARS_X0_MIN = 280.0
AMOUNT_X0_MIN = 500.0

SKIP_FIRST_WORDS = ("Page", "Transaction", "Note:")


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
    meta = Metadata()
    meta.account_number = find_first(r"Account Number:\s*([^\n]+)", first_page_text) or ""
    meta.account_title = find_first(r"Account Title:\s*([^\n]+)", first_page_text) or ""
    meta.branch = find_first(r"\n([^\n]*Branch[^\n]*)\n", first_page_text) or ""
    meta.opening_balance = parse_number(find_first(r"Opening Balance:\s*([\d,]+\.\d{2})", first_page_text)) or 0.0
    meta.closing_balance = parse_number(find_first(r"Closing Balance:\s*([\d,]+\.\d{2})", first_page_text)) or 0.0
    meta.from_date = find_first(r"From Date:\s*([\d\-A-Z]+)", first_page_text) or ""
    meta.to_date = find_first(r"To Date:\s*([\d\-A-Z]+)", first_page_text) or ""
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
            rows = group_words_binned(page.extract_words())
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
                        amt_val = parse_number(amt_tok["text"])
                        if abs(amt_tok["x1"] - DEBIT_X1) <= abs(amt_tok["x1"] - CREDIT_X1):
                            debit = amt_val
                        else:
                            credit = amt_val
                    balance = parse_number(bal_tok["text"]) if bal_tok is not None else None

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

    return metadata, transactions