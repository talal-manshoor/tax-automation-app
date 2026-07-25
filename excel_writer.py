"""
Excel writer for parsed bank statements.

Creates a workbook with three sheets:
  1. Account Info   - metadata (key-value pairs)
  2. Transactions   - full transaction ledger with formatting
  3. Summary        - credit/debit analysis, category breakdown, stats
"""

from collections import defaultdict
from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter


FONT_HEADER = Font(name="Arial", bold=True, size=11, color="FFFFFF")
FONT_LABEL = Font(name="Arial", bold=True, size=11)
FONT_VALUE = Font(name="Arial", size=11)
FONT_TITLE = Font(name="Arial", bold=True, size=14)
FONT_SECTION = Font(name="Arial", bold=True, size=12, color="2F5496")

FILL_HEADER = PatternFill(start_color="2F5496", end_color="2F5496", fill_type="solid")
FILL_ALT_ROW = PatternFill(start_color="D6E4F0", end_color="D6E4F0", fill_type="solid")
FILL_META_LABEL = PatternFill(start_color="E2EFDA", end_color="E2EFDA", fill_type="solid")
FILL_CREDIT = PatternFill(start_color="C6EFCE", end_color="C6EFCE", fill_type="solid")
FILL_DEBIT = PatternFill(start_color="FFC7CE", end_color="FFC7CE", fill_type="solid")
FILL_SUMMARY_HEADER = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
FILL_STAT_LABEL = PatternFill(start_color="F2F2F2", end_color="F2F2F2", fill_type="solid")

ALIGN_LEFT = Alignment(horizontal="left", vertical="center", wrap_text=True)
ALIGN_RIGHT = Alignment(horizontal="right", vertical="center")
ALIGN_CENTER = Alignment(horizontal="center", vertical="center")

THIN_BORDER = Border(
    left=Side(style="thin", color="B4C6E7"),
    right=Side(style="thin", color="B4C6E7"),
    top=Side(style="thin", color="B4C6E7"),
    bottom=Side(style="thin", color="B4C6E7"),
)

NUMBER_FMT = '#,##0.00'


def _write_metadata_sheet(ws, metadata):
    ws.title = "Account Info"
    ws.merge_cells("A1:B1")
    cell = ws["A1"]
    cell.value = "Account Statement Summary"
    cell.font = FONT_TITLE
    cell.alignment = Alignment(horizontal="center", vertical="center")

    fields = [
        ("Account Title", metadata.account_title),
        ("Account Number", metadata.account_number),
        ("IBAN", metadata.iban),
        ("Registered Address", metadata.registered_address),
        ("Branch", metadata.branch),
        ("Nature of Account", metadata.nature_of_account),
        ("Currency", metadata.currency),
        ("Date of Account Opened", metadata.date_of_account_opened),
        ("Registered Contact", metadata.registered_contact),
        ("Statement From Date", metadata.from_date),
        ("Statement To Date", metadata.to_date),
        ("Total Pages", metadata.total_pages),
        ("Opening Balance", metadata.opening_balance),
        ("Closing Balance", metadata.closing_balance),
    ]

    for i, (label, value) in enumerate(fields, start=3):
        lc = ws.cell(row=i, column=1, value=label)
        lc.font = FONT_LABEL
        lc.fill = FILL_META_LABEL
        lc.border = THIN_BORDER
        lc.alignment = ALIGN_LEFT

        vc = ws.cell(row=i, column=2, value=value)
        vc.font = FONT_VALUE
        vc.border = THIN_BORDER
        vc.alignment = ALIGN_LEFT

        if isinstance(value, (int, float)) and label in ("Opening Balance", "Closing Balance"):
            vc.number_format = NUMBER_FMT
            vc.alignment = ALIGN_RIGHT

    ws.column_dimensions["A"].width = 28
    ws.column_dimensions["B"].width = 50


def _write_transactions_sheet(ws, transactions):
    ws.title = "Transactions"
    headers = ["Date", "Description", "Cheq/Inst#", "Debit", "Credit", "Balance"]
    col_widths = [14, 55, 22, 16, 16, 16]

    for col_idx, header in enumerate(headers, start=1):
        cell = ws.cell(row=1, column=col_idx, value=header)
        cell.font = FONT_HEADER
        cell.fill = FILL_HEADER
        cell.alignment = ALIGN_CENTER
        cell.border = THIN_BORDER

    for row_idx, txn in enumerate(transactions, start=2):
        values = [txn.date, txn.description, txn.cheq_inst, txn.debit, txn.credit, txn.balance]
        for col_idx, val in enumerate(values, start=1):
            cell = ws.cell(row=row_idx, column=col_idx, value=val)
            cell.font = FONT_VALUE
            cell.border = THIN_BORDER
            if row_idx % 2 == 0:
                cell.fill = FILL_ALT_ROW
            if col_idx in (4, 5, 6) and val is not None:
                cell.number_format = NUMBER_FMT
                cell.alignment = ALIGN_RIGHT
            elif col_idx == 1:
                cell.alignment = ALIGN_CENTER
            else:
                cell.alignment = ALIGN_LEFT

    for col_idx, width in enumerate(col_widths, start=1):
        ws.column_dimensions[get_column_letter(col_idx)].width = width

    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:F{len(transactions) + 1}"


def _categorize_transaction(desc):
    """Categorize a transaction based on its description."""
    desc_upper = (desc or "").upper()

    if any(k in desc_upper for k in ["ATM", "CASH WITHDRAWAL", "1-LINK", "1LINK"]):
        return "ATM / Cash Withdrawal"
    if any(k in desc_upper for k in ["POS TRAN", "POS TRANSACTION", "MERCHANT"]):
        return "POS / Merchant"
    if any(k in desc_upper for k in ["RAAST", "FUND TRANSFER", "FUNDS TRANSFER"]):
        return "Fund Transfer (Raast)"
    if any(k in desc_upper for k in ["IBFT", "INTER BANK", "MONEY TRANSFERRED"]):
        return "IBFT / Inter-Bank"
    if any(k in desc_upper for k in ["SALARY"]):
        return "Salary"
    if any(k in desc_upper for k in ["REMITTANCE", "COMMERCIAL REMITTANCE"]):
        return "Remittance"
    if any(k in desc_upper for k in ["BILL PAID", "1BILL", "BILL PAYMENT"]):
        return "Bill Payment"
    if any(k in desc_upper for k in ["FEE", "CHARGES", "EXCISE", "ANNUAL FEE", "MAINTENANCE"]):
        return "Fees / Charges / Tax"
    if any(k in desc_upper for k in ["ONLINE PURCHASE"]):
        return "Online Purchase"
    if any(k in desc_upper for k in ["MONEY RECEIVED", "RECEIVED"]):
        return "Money Received"
    if any(k in desc_upper for k in ["INTERNAL FUNDS", "FUNDTRANSFER", "AC TRANSFER"]):
        return "Internal Transfer"
    return "Other"


def _write_summary_sheet(ws, metadata, transactions):
    ws.title = "Summary"
    row = 1

    def write_section_header(text, r):
        ws.merge_cells(f"A{r}:E{r}")
        c = ws.cell(row=r, column=1, value=text)
        c.font = FONT_SECTION
        c.alignment = ALIGN_LEFT
        return r + 1

    def write_stat_row(label, value, r, fmt=None):
        lc = ws.cell(row=r, column=1, value=label)
        lc.font = FONT_LABEL
        lc.fill = FILL_STAT_LABEL
        lc.border = THIN_BORDER
        vc = ws.cell(row=r, column=2, value=value)
        vc.font = FONT_VALUE
        vc.border = THIN_BORDER
        if fmt:
            vc.number_format = fmt
        vc.alignment = ALIGN_RIGHT
        return r + 1

    def write_table_header(headers, r):
        for i, h in enumerate(headers, start=1):
            c = ws.cell(row=r, column=i, value=h)
            c.font = FONT_HEADER
            c.fill = FILL_SUMMARY_HEADER
            c.alignment = ALIGN_CENTER
            c.border = THIN_BORDER
        return r + 1

    # -- Overview Stats --
    row = write_section_header("Overview", row)
    row += 1

    total_debit = sum(t.debit or 0 for t in transactions)
    total_credit = sum(t.credit or 0 for t in transactions)
    debit_txns = [t for t in transactions if t.debit and t.debit > 0]
    credit_txns = [t for t in transactions if t.credit and t.credit > 0]

    row = write_stat_row("Total Transactions", len(transactions), row)
    row = write_stat_row("Opening Balance", metadata.opening_balance, row, NUMBER_FMT)
    row = write_stat_row("Closing Balance", metadata.closing_balance, row, NUMBER_FMT)
    row = write_stat_row("Net Change", metadata.closing_balance - metadata.opening_balance, row, NUMBER_FMT)
    row += 1

    # -- Debit Summary --
    row = write_section_header("Debit Summary (Money Out)", row)
    row += 1
    row = write_stat_row("Total Debit Transactions", len(debit_txns), row)
    row = write_stat_row("Total Debited", total_debit, row, NUMBER_FMT)
    if debit_txns:
        row = write_stat_row("Average Debit", total_debit / len(debit_txns), row, NUMBER_FMT)
        row = write_stat_row("Largest Debit", max(t.debit for t in debit_txns), row, NUMBER_FMT)
        row = write_stat_row("Smallest Debit", min(t.debit for t in debit_txns), row, NUMBER_FMT)
    row += 1

    # -- Credit Summary --
    row = write_section_header("Credit Summary (Money In)", row)
    row += 1
    row = write_stat_row("Total Credit Transactions", len(credit_txns), row)
    row = write_stat_row("Total Credited", total_credit, row, NUMBER_FMT)
    if credit_txns:
        row = write_stat_row("Average Credit", total_credit / len(credit_txns), row, NUMBER_FMT)
        row = write_stat_row("Largest Credit", max(t.credit for t in credit_txns), row, NUMBER_FMT)
        row = write_stat_row("Smallest Credit", min(t.credit for t in credit_txns), row, NUMBER_FMT)
    row += 1

    # -- Fees/Charges/Tax --
    fee_txns = [t for t in transactions if _categorize_transaction(t.description) == "Fees / Charges / Tax"]
    total_fees = sum(t.debit or 0 for t in fee_txns)
    row = write_section_header("Fees, Charges & Tax", row)
    row += 1
    row = write_stat_row("Total Fee/Tax Transactions", len(fee_txns), row)
    row = write_stat_row("Total Fees/Charges/Tax Paid", total_fees, row, NUMBER_FMT)
    row += 1

    # -- Category Breakdown (Debits) --
    row = write_section_header("Debit Breakdown by Category", row)
    row += 1
    row = write_table_header(["Category", "Count", "Total Amount", "% of Debits"], row)

    debit_by_cat = defaultdict(lambda: {"count": 0, "total": 0.0})
    for t in debit_txns:
        cat = _categorize_transaction(t.description)
        debit_by_cat[cat]["count"] += 1
        debit_by_cat[cat]["total"] += t.debit or 0

    sorted_cats = sorted(debit_by_cat.items(), key=lambda x: -x[1]["total"])
    for cat, data in sorted_cats:
        pct = (data["total"] / total_debit * 100) if total_debit else 0
        ws.cell(row=row, column=1, value=cat).font = FONT_VALUE
        ws.cell(row=row, column=1).border = THIN_BORDER
        ws.cell(row=row, column=2, value=data["count"]).font = FONT_VALUE
        ws.cell(row=row, column=2).border = THIN_BORDER
        ws.cell(row=row, column=2).alignment = ALIGN_RIGHT
        c = ws.cell(row=row, column=3, value=data["total"])
        c.font = FONT_VALUE
        c.number_format = NUMBER_FMT
        c.border = THIN_BORDER
        c.alignment = ALIGN_RIGHT
        c = ws.cell(row=row, column=4, value=round(pct, 1))
        c.font = FONT_VALUE
        c.number_format = '0.0"%"'
        c.border = THIN_BORDER
        c.alignment = ALIGN_RIGHT
        if row % 2 == 0:
            for ci in range(1, 5):
                ws.cell(row=row, column=ci).fill = FILL_ALT_ROW
        row += 1

    row += 1

    # -- Category Breakdown (Credits) --
    row = write_section_header("Credit Breakdown by Category", row)
    row += 1
    row = write_table_header(["Category", "Count", "Total Amount", "% of Credits"], row)

    credit_by_cat = defaultdict(lambda: {"count": 0, "total": 0.0})
    for t in credit_txns:
        cat = _categorize_transaction(t.description)
        credit_by_cat[cat]["count"] += 1
        credit_by_cat[cat]["total"] += t.credit or 0

    sorted_cats = sorted(credit_by_cat.items(), key=lambda x: -x[1]["total"])
    for cat, data in sorted_cats:
        pct = (data["total"] / total_credit * 100) if total_credit else 0
        ws.cell(row=row, column=1, value=cat).font = FONT_VALUE
        ws.cell(row=row, column=1).border = THIN_BORDER
        ws.cell(row=row, column=2, value=data["count"]).font = FONT_VALUE
        ws.cell(row=row, column=2).border = THIN_BORDER
        ws.cell(row=row, column=2).alignment = ALIGN_RIGHT
        c = ws.cell(row=row, column=3, value=data["total"])
        c.font = FONT_VALUE
        c.number_format = NUMBER_FMT
        c.border = THIN_BORDER
        c.alignment = ALIGN_RIGHT
        c = ws.cell(row=row, column=4, value=round(pct, 1))
        c.font = FONT_VALUE
        c.number_format = '0.0"%"'
        c.border = THIN_BORDER
        c.alignment = ALIGN_RIGHT
        if row % 2 == 0:
            for ci in range(1, 5):
                ws.cell(row=row, column=ci).fill = FILL_ALT_ROW
        row += 1

    row += 1

    # -- Monthly Breakdown --
    row = write_section_header("Monthly Summary", row)
    row += 1
    row = write_table_header(["Month", "Debit Count", "Total Debited", "Credit Count", "Total Credited"], row)

    monthly = defaultdict(lambda: {"d_count": 0, "d_total": 0.0, "c_count": 0, "c_total": 0.0})
    for t in transactions:
        # Extract month-year from date (handles DD-MM-YYYY, DD Mon YYYY, Mon DD YYYY etc)
        date_str = t.date or ""
        month_key = date_str[:7] if "-" in date_str else date_str  # rough grouping
        # Try to normalize
        import re
        if m := re.match(r"(\d{2})-(\d{2})-(\d{4})", date_str):
            month_key = f"{m.group(3)}-{m.group(2)}"
        elif m := re.match(r"(\d{1,2})\s+(\w{3})\s+(\d{4})", date_str):
            month_key = f"{m.group(3)}-{m.group(2)}"
        elif m := re.match(r"(\d{2})-(\w{3})-(\d{4})", date_str):
            month_key = f"{m.group(3)}-{m.group(2)}"
        elif m := re.match(r"(\w{3})\s+(\d{1,2}),?\s*(\d{4})", date_str):
            month_key = f"{m.group(3)}-{m.group(1)}"

        if t.debit and t.debit > 0:
            monthly[month_key]["d_count"] += 1
            monthly[month_key]["d_total"] += t.debit
        if t.credit and t.credit > 0:
            monthly[month_key]["c_count"] += 1
            monthly[month_key]["c_total"] += t.credit

    for month, data in sorted(monthly.items()):
        ws.cell(row=row, column=1, value=month).font = FONT_VALUE
        ws.cell(row=row, column=1).border = THIN_BORDER
        ws.cell(row=row, column=2, value=data["d_count"]).font = FONT_VALUE
        ws.cell(row=row, column=2).border = THIN_BORDER
        ws.cell(row=row, column=2).alignment = ALIGN_RIGHT
        c = ws.cell(row=row, column=3, value=data["d_total"])
        c.font = FONT_VALUE
        c.number_format = NUMBER_FMT
        c.border = THIN_BORDER
        c.alignment = ALIGN_RIGHT
        ws.cell(row=row, column=4, value=data["c_count"]).font = FONT_VALUE
        ws.cell(row=row, column=4).border = THIN_BORDER
        ws.cell(row=row, column=4).alignment = ALIGN_RIGHT
        c = ws.cell(row=row, column=5, value=data["c_total"])
        c.font = FONT_VALUE
        c.number_format = NUMBER_FMT
        c.border = THIN_BORDER
        c.alignment = ALIGN_RIGHT
        row += 1

    ws.column_dimensions["A"].width = 32
    ws.column_dimensions["B"].width = 18
    ws.column_dimensions["C"].width = 20
    ws.column_dimensions["D"].width = 18
    ws.column_dimensions["E"].width = 20


def create_excel(metadata, transactions):
    wb = Workbook()
    ws_meta = wb.active
    _write_metadata_sheet(ws_meta, metadata)
    ws_txn = wb.create_sheet()
    _write_transactions_sheet(ws_txn, transactions)
    ws_summary = wb.create_sheet()
    _write_summary_sheet(ws_summary, metadata, transactions)

    buffer = BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return buffer.getvalue()
