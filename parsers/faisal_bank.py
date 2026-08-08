"""
Faisal Bank 'Account Statement' PDFs -- clean ruled tables, extracted directly
via pdfplumber's "lines" strategy.

Table 0: Metadata (Title, IBAN, Address, Account#, Contact, Branch, Currency)
Table 1: Transactions (Date, Description, Withdrawals, Deposits, Balance)
Date format: "Mon DD, YYYY" (e.g. "Jul 07, 2026")
"""

import re

import pdfplumber

from parsers.models import Metadata, Transaction
from parsers.utils import parse_number


def _extract_metadata_from_tables(tables, full_text):
    meta = Metadata()

    if tables and len(tables) >= 1:
        for row in tables[0]:
            for i, cell in enumerate(row):
                if not cell:
                    continue
                cell = cell.strip()

                if cell == "Title:" and i + 1 < len(row) and row[i + 1]:
                    meta.account_title = row[i + 1].strip()

                if cell == "IBAN:" and i + 1 < len(row) and row[i + 1]:
                    meta.iban = row[i + 1].strip()

                if "Account #:" in cell and i + 1 < len(row) and row[i + 1]:
                    meta.account_number = row[i + 1].strip()

                if cell == "Account Type:" and i + 1 < len(row) and row[i + 1]:
                    meta.nature_of_account = row[i + 1].strip()

                if cell == "Currency:" and i + 1 < len(row) and row[i + 1]:
                    meta.currency = row[i + 1].strip()

                if cell == "Contact #:" and i + 1 < len(row) and row[i + 1]:
                    meta.registered_contact = row[i + 1].strip()

                if "Mailing" in cell or "Address:" in cell:
                    if i + 1 < len(row) and row[i + 1]:
                        meta.registered_address = row[i + 1].strip().replace("\n", " ")

                if "Branch" in cell:
                    if i + 1 < len(row) and row[i + 1]:
                        meta.branch = row[i + 1].strip().replace("\n", " ")

    if m := re.search(r"Duration From:\s*(.+?)\s+To:\s*(.+?)$", full_text, re.MULTILINE):
        meta.from_date = m.group(1).strip()
        meta.to_date = m.group(2).strip()
    elif m := re.search(r"From:\s*(.+?)\s+To:\s*(.+?)$", full_text, re.MULTILINE):
        meta.from_date = m.group(1).strip()
        meta.to_date = m.group(2).strip()

    return meta


def parse_statement(pdf_file):
    with pdfplumber.open(pdf_file) as pdf:
        all_tables = []
        full_text = ""

        for page in pdf.pages:
            text = page.extract_text() or ""
            full_text += text + "\n"
            tables = page.extract_tables({
                "vertical_strategy": "lines",
                "horizontal_strategy": "lines",
            })
            all_tables.extend(tables)

        metadata = _extract_metadata_from_tables(all_tables, full_text)
        metadata.total_pages = len(pdf.pages)

        transactions = []
        txn_table = None

        for table in all_tables:
            if not table:
                continue
            header_text = " ".join(str(c or "") for c in table[0]).lower()
            if "date" in header_text and ("withdrawal" in header_text or "deposit" in header_text or "description" in header_text):
                txn_table = table
                break

        if txn_table is None:
            return metadata, transactions

        for row in txn_table[1:]:
            if len(row) < 5:
                continue

            date_str = (row[0] or "").strip()
            desc_str = (row[1] or "").strip()
            withdrawal_str = (row[2] or "").strip() if len(row) > 2 else ""
            deposit_str = (row[3] or "").strip() if len(row) > 3 else ""
            balance_str = (row[4] or "").strip() if len(row) > 4 else ""

            if "Opening Balance" in desc_str:
                metadata.opening_balance = parse_number(balance_str, zero_as_none=True) or 0.0
                continue
            if "Closing Balance" in desc_str:
                metadata.closing_balance = parse_number(balance_str, zero_as_none=True) or 0.0
                continue
            if "Total" in desc_str:
                continue
            if not date_str:
                continue

            transactions.append(Transaction(
                date=date_str,
                description=desc_str,
                cheq_inst="",
                debit=parse_number(withdrawal_str, zero_as_none=True),
                credit=parse_number(deposit_str, zero_as_none=True),
                balance=parse_number(balance_str, zero_as_none=True),
            ))

    return metadata, transactions