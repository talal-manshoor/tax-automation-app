"""
Parser for MCB Bank "Account Statement" PDFs.

Layout notes (as of the July 2026 statement format):
  - Page 1 header has "<account_number> | <account_title>", then
    "Opening Balance : x", "Closing Balance : x", "Currency : x".
  - Every page repeats a small header ("Account Statement",
    "Date Description Reference Number Amount Balance") which is skipped.
  - Each transaction is one logical row: Date, Description, Reference
    Number, Amount (suffixed Dr/Cr), Balance. Unlike Askari, plain text
    extraction already puts the whole first line of a row in the correct
    left-to-right order, so no word-position math is needed here.
  - Long descriptions wrap onto extra lines with no leading date and no
    trailing "<ref> <amount>Dr/Cr <balance>" pattern -- those are stitched
    onto the previous transaction's description.
  - MCB lists transactions newest-first (unlike Askari, which is oldest-
    first) -- this doesn't affect parsing, just note it if you reconcile
    running balances.

Uses the same shared `Metadata` / `Transaction` dataclasses as the other
bank parsers (see parsers/bank_alfalah.py) so every parser in this project
returns identical, interchangeable objects.
"""

import re

import pdfplumber

from parsers.bank_alfalah import Metadata, Transaction

# DD Mon YYYY <description> <reference number> <amount>Dr/Cr <balance>
TRANSACTION_LINE = re.compile(
    r'^(\d{1,2} [A-Za-z]{3} \d{4})\s+(.*?)\s+(\d{5,})\s+([\d,]+\.\d+)\s*(Dr|Cr)\s+([\d,]+\.\d+)\s*$'
)

SKIP_LINE_PREFIXES = ("Account Statement", "Date Description", "Note:")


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


def parse_statement(pdf_file):
    with pdfplumber.open(pdf_file) as pdf:
        first_page_text = pdf.pages[0].extract_text() or ""

        def find(pattern, text=first_page_text):
            m = re.search(pattern, text)
            return m.group(1).strip() if m else None

        acc_line = find(r"\n(\d+ \| .+)\n")
        account_number = account_title = ""
        if acc_line:
            parts = acc_line.split("|")
            account_number = parts[0].strip()
            account_title = parts[1].strip() if len(parts) > 1 else ""

        opening_balance = _parse_number(find(r"Opening Balance\s*:\s*([\d,]+\.\d+)")) or 0.0
        closing_balance = _parse_number(find(r"Closing Balance\s*:\s*([\d,]+\.\d+)")) or 0.0
        currency = find(r"Currency\s*:\s*(\w+)") or "PKR"

        transactions = []
        current = None

        for page in pdf.pages:
            text = page.extract_text() or ""
            for line in text.split("\n"):
                line = line.strip()
                if not line or line.startswith(SKIP_LINE_PREFIXES):
                    continue

                m = TRANSACTION_LINE.match(line)
                if m:
                    date_str, desc, ref_no, amount, dc, balance = m.groups()
                    amt_val = _parse_number(amount)
                    current = Transaction(
                        date=date_str,
                        description=desc.strip(),
                        cheq_inst=ref_no,
                        debit=amt_val if dc == "Dr" else None,
                        credit=amt_val if dc == "Cr" else None,
                        balance=_parse_number(balance),
                    )
                    transactions.append(current)
                else:
                    # Footer line (page number / timestamp) or wrapped
                    # continuation of the previous row's description.
                    if current is not None:
                        current.description = (current.description + " " + line).strip()

        # MCB statements don't print an explicit "From Date"/"To Date" like
        # Askari does -- derive the period from the transactions themselves
        # (list is newest-first, so the last txn is the earliest date).
        from_date = transactions[-1].date if transactions else ""
        to_date = transactions[0].date if transactions else ""

        metadata = Metadata(
            account_title=account_title,
            account_number=account_number,
            currency=currency,
            from_date=from_date,
            to_date=to_date,
            total_pages=len(pdf.pages),
            opening_balance=opening_balance,
            closing_balance=closing_balance,
        )

    # Always return a real list, even if nothing matched -- never return
    # None here, or callers doing `sum(t.debit for t in txns)` will crash
    # with "NoneType is not iterable".
    return metadata, transactions