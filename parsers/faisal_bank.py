"""
Faisal Bank Statement PDF Parser.

Faisal Bank 'Account Statement' PDFs have clean ruled tables that
pdfplumber can extract directly with the "lines" strategy.

Table 0: Metadata (Title, IBAN, Address, Account#, Contact, Branch, Currency)
Table 1: Transactions (Date, Description, Withdrawals, Deposits, Balance)
         Includes Opening Balance, Closing Balance, Total rows.

Date format: "Mon DD, YYYY" (e.g. "Jul 07, 2026")
"""

import re
from parsers.bank_alfalah import Metadata, Transaction


def _parse_number(text):
    if not text:
        return None
    cleaned = text.strip().replace(",", "")
    if not cleaned or cleaned == "0.00" or cleaned == "0":
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None


def _extract_metadata_from_tables(tables, full_text):
    meta = Metadata()

    if tables and len(tables) >= 1:
        meta_table = tables[0]
        for row in meta_table:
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

    # From/To dates from the header text
    if m := re.search(r"Duration From:\s*(.+?)\s+To:\s*(.+?)$", full_text, re.MULTILINE):
        meta.from_date = m.group(1).strip()
        meta.to_date = m.group(2).strip()
    elif m := re.search(r"From:\s*(.+?)\s+To:\s*(.+?)$", full_text, re.MULTILINE):
        meta.from_date = m.group(1).strip()
        meta.to_date = m.group(2).strip()

    return meta


def parse_statement(pdf_file):
    import pdfplumber

    with pdfplumber.open(pdf_file) as pdf:
        # Faisal Bank has clean ruled tables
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

        # Find the transaction table (has Date, Description, Withdrawals/Deposits/Balance)
        transactions = []
        txn_table = None

        for table in all_tables:
            if not table:
                continue
            header = table[0]
            header_text = " ".join(str(c or "") for c in header).lower()
            if "date" in header_text and ("withdrawal" in header_text or "deposit" in header_text or "description" in header_text):
                txn_table = table
                break

        if txn_table is None:
            return metadata, transactions

        # Parse transaction rows (skip header)
        for row in txn_table[1:]:
            if len(row) < 5:
                continue

            date_str = (row[0] or "").strip()
            desc_str = (row[1] or "").strip()
            withdrawal_str = (row[2] or "").strip() if len(row) > 2 else ""
            deposit_str = (row[3] or "").strip() if len(row) > 3 else ""
            balance_str = (row[4] or "").strip() if len(row) > 4 else ""

            # Skip special rows
            if "Opening Balance" in desc_str:
                metadata.opening_balance = _parse_number(balance_str) or 0.0
                continue
            if "Closing Balance" in desc_str:
                metadata.closing_balance = _parse_number(balance_str) or 0.0
                continue
            if "Total" in desc_str:
                continue
            if not date_str and not desc_str:
                continue

            # Only process rows with a date
            if not date_str:
                continue

            txn = Transaction(
                date=date_str,
                description=desc_str,
                cheq_inst="",
                debit=_parse_number(withdrawal_str),
                credit=_parse_number(deposit_str),
                balance=_parse_number(balance_str),
            )
            transactions.append(txn)

    return metadata, transactions
