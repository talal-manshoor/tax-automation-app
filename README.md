# Bank Statement PDF to Excel Converter

A Streamlit application that converts Pakistani bank statement PDFs into structured Excel files.

## Features

- Convert bank statement PDFs to Excel
- Extract account information and transactions
- Generate a summary with basic financial analytics
- Support for multiple PDF uploads
- Easy-to-use Streamlit interface

## Supported Banks

- Bank Alfalah
- Meezan Bank
- UBL (United Bank Limited)
- Faisal Bank

## Output

Each PDF is converted into an Excel workbook containing:

- **Account Info** – Customer and account details
- **Transactions** – Complete transaction history
- **Summary** – Totals, balances, categories, and monthly overview

## Installation

```bash
pip install -r requirements.txt
```

## Run

```bash
streamlit run app.py
```

Or on Windows:

```text
run_windows.bat
```

## Project Structure

```
.
├── app.py
├── excel_writer.py
├── requirements.txt
├── run_windows.bat
├── README.md
└── parsers/
    ├── bank_alfalah.py
    ├── meezan_bank.py
    ├── ubl_bank.py
    └── faisal_bank.py
```

## Usage

1. Start the application.
2. Upload one or more bank statement PDFs.
3. Select the bank.
4. Click **Convert**.
5. Download the generated Excel files.

## Adding a New Bank

1. Create a new parser inside the `parsers/` folder.
2. Implement the `parse_statement()` function.
3. Register the parser in `app.py`.

## Requirements

- Python 3.10+
- Streamlit
- pdfplumber
- openpyxl

## License

Internal project.