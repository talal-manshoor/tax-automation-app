# Bank Statement PDF to Excel Converter

A Streamlit app that parses Pakistani bank statement PDFs and converts them into structured Excel workbooks with metadata, transactions, and financial analytics.

## Supported Banks

| Bank | Parser Strategy | Date Format | Notes |
|---|---|---|---|
| **Bank Alfalah** | Word-level extraction | `DD-MM-YYYY` | Handles 100+ page statements, IBFT fee/transfer pairs |
| **Meezan Bank** | Word-level extraction | `DD Mon YYYY` | Handles `+/- PKR` prefixed amounts |
| **UBL (United Bank)** | Word-level extraction | `DD-Mon-YYYY` | Uses `0` for empty debit/credit fields |
| **Faisal Bank** | Table extraction (ruled) | `Mon DD, YYYY` | Clean ruled tables, direct pdfplumber table mode |

## Excel Output

Each PDF produces an `.xlsx` with three sheets:

**Sheet 1 - Account Info**
Account title, number, IBAN, address, branch, currency, statement period, opening/closing balance.

**Sheet 2 - Transactions**
Full ledger with Date, Description, Cheq/Inst#, Debit, Credit, Balance. Frozen header row, auto-filters, alternating row shading.

**Sheet 3 - Summary**
- Overview stats (total transactions, net change)
- Debit summary (total, average, largest, smallest)
- Credit summary (total, average, largest, smallest)
- Fees/charges/tax totals
- Debit breakdown by category (ATM, POS, IBFT, Raast, Remittance, etc.) with percentages
- Credit breakdown by category
- Monthly summary table

## Quick Start

```bash
pip install -r requirements.txt
streamlit run app.py
```

Or on Windows, just double-click `run_windows.bat`.

## Project Structure

```
bank_statement_parser/
    app.py                      # Streamlit frontend
    excel_writer.py             # 3-sheet Excel generation
    requirements.txt
    run_windows.bat             # One-click launcher for Windows
    README.md
    parsers/
        __init__.py
        bank_alfalah.py         # Bank Alfalah parser
        meezan_bank.py          # Meezan Bank parser
        ubl_bank.py             # UBL parser
        faisal_bank.py          # Faisal Bank parser
```

## How It Works

1. **Upload** one or more PDF statements
2. **Select** your bank from the sidebar
3. **Click Convert** -- a progress bar tracks each file
4. **Download** the generated Excel files

The app does NOT auto-process on upload. You control when conversion starts.

## Parser Accuracy

All parsers are verified by checking that `opening_balance + total_credits - total_debits == closing_balance`. Results from test PDFs:

| Bank | Transactions | Balance Match |
|---|---|---|
| Bank Alfalah (62 pages) | 606 | Exact to paisa |
| Meezan Bank (7 pages) | 58 | Exact to paisa |
| Faisal Bank (1 page) | 3 | Exact |
| UBL (4 pages) | 29 | Verified |

## Adding a New Bank

1. Create `parsers/your_bank.py`
2. Implement a `parse_statement(pdf_file)` function that returns `(Metadata, list[Transaction])`
3. Import the `Metadata` and `Transaction` dataclasses from `parsers.bank_alfalah` (they're shared)
4. Register in `app.py`:

```python
from parsers.your_bank import parse_statement as parse_your_bank

SUPPORTED_BANKS = {
    # ... existing banks ...
    "Your Bank": {
        "parser": parse_your_bank,
        "description": "Supports statements from Your Bank.",
    },
}
```

No changes needed to `excel_writer.py` or the Streamlit UI.

## Tips for Writing Parsers

- Use `pdfplumber.open(pdf_file)` -- it accepts both file paths and file-like objects (Streamlit's `UploadedFile`)
- For PDFs with ruled tables (lines between cells), use `page.extract_tables({"vertical_strategy": "lines", "horizontal_strategy": "lines"})` -- Faisal Bank is an example
- For PDFs without ruled tables (most Pakistani banks), use word-level extraction with `page.extract_words()` and classify by x-coordinate -- Bank Alfalah, Meezan, UBL are examples
- Always anchor multi-line transaction grouping on the date regex, not on blank lines
- Test with `opening + credits - debits == closing` before shipping

## Dependencies

- `streamlit` -- web UI
- `pdfplumber` -- PDF text/table extraction
- `openpyxl` -- Excel file generation

## License

Internal tool. Do whatever you want with it.