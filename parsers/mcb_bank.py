"""
MCB Bank 'Account Statement' PDFs.

Each transaction is one logical row: Date, Description, Reference Number,
Amount (suffixed Dr/Cr), Balance -- plain text extraction already puts these
in correct left-to-right order, no word-position math needed. Long
descriptions wrap onto extra lines with no leading date and no trailing
"<ref> <amount>Dr/Cr <balance>" pattern -- stitched onto the previous
transaction. MCB lists transactions newest-first.
"""

import re

import pdfplumber

from parsers.models import Metadata, Transaction
from parsers.utils import parse_number, find_first

# DD Mon YYYY <description> <reference number> <amount>Dr/Cr <balance>
TRANSACTION_LINE = re.compile(
    r'^(\d{1,2} [A-Za-z]{3} \d{4})\s+(.*?)\s+(\d{5,})\s+([\d,]+\.\d+)\s*(Dr|Cr)\s+([\d,]+\.\d+)\s*$'
)

SKIP_LINE_PREFIXES = ("Account Statement", "Date Description", "Note:")


def parse_statement(pdf_file):
    with pdfplumber.open(pdf_file) as pdf:
        first_page_text = pdf.pages[0].extract_text() or ""

        acc_line = find_first(r"\n(\d+ \| .+)\n", first_page_text)
        account_number = account_title = ""
        if acc_line:
            parts = acc_line.split("|")
            account_number = parts[0].strip()
            account_title = parts[1].strip() if len(parts) > 1 else ""

        opening_balance = parse_number(find_first(r"Opening Balance\s*:\s*([\d,]+\.\d+)", first_page_text)) or 0.0
        closing_balance = parse_number(find_first(r"Closing Balance\s*:\s*([\d,]+\.\d+)", first_page_text)) or 0.0
        currency = find_first(r"Currency\s*:\s*(\w+)", first_page_text) or "PKR"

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
                    amt_val = parse_number(amount)
                    current = Transaction(
                        date=date_str,
                        description=desc.strip(),
                        cheq_inst=ref_no,
                        debit=amt_val if dc == "Dr" else None,
                        credit=amt_val if dc == "Cr" else None,
                        balance=parse_number(balance),
                    )
                    transactions.append(current)
                else:
                    # Footer line, or wrapped continuation of the description
                    if current is not None:
                        current.description = (current.description + " " + line).strip()

        # MCB doesn't print explicit From/To Date -- derive from the
        # transactions (list is newest-first, so the last one is earliest).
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

    return metadata, transactions