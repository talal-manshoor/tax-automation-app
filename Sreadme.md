# Bank Statement Parser and Excel Converter

A modern Python application that converts Pakistani bank statement PDFs into structured Excel files using a dedicated backend API and Streamlit frontend.

## What it does

- Parses PDF bank statements from supported Pakistani banks
- Converts transactions and account metadata into Excel workbooks
- Produces a polished output with:
  - Account Info sheet
  - Transactions sheet
  - Summary sheet with analytics and categories
- Supports multiple PDF uploads in the frontend
- Provides a backend API for conversion and bank discovery

## New architecture

- `tax-automation-app/backend` — FastAPI backend exposing `/health`, `/banks`, and `/convert`
- `tax-automation-app/frontend` — Streamlit UI for uploading files and downloading Excel output
- `tax-automation-app/excel_writer.py` — Excel workbook generator with formatting and summary analytics
- `tax-automation-app/parsers/` — Bank-specific PDF parsers

## Supported banks

- Bank Alfalah
- Meezan Bank
- UBL (United Bank Limited)
- Faisal Bank
- Askari Bank
- MCB Bank

## Getting started

1. Install dependencies:

```bash
cd tax-automation-app
pip install -r requirements.txt
```

2. Start the backend:

```bash
cd tax-automation-app
uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

Or use:

- `run_backend.bat` on Windows
- `run_backend.sh` on Linux/macOS

3. Start the frontend:

```bash
cd tax-automation-app
streamlit run frontend/app.py
```

Or use:

- `run_frontend.bat` on Windows
- `run_frontend.sh` on Linux/macOS

## Frontend usage

1. Open the Streamlit app in your browser.
2. Select a supported bank from the sidebar.
3. Upload one or more bank statement PDFs.
4. Click the convert button.
5. Download the generated Excel files.

## Backend API

- `GET /health` — health check
- `GET /banks` — list available banks and parser metadata
- `POST /convert?bank=<bank_key>` — upload a PDF and receive parsed Excel output

## Project structure

```
TaxApp/
├── Sreadme.md
└── tax-automation-app/
    ├── backend/
    │   ├── __init__.py
    │   ├── config.py
    │   ├── main.py
    │   └── schemas.py
    ├── frontend/
    │   └── app.py
    ├── excel_writer.py
    ├── parsers/
    │   ├── askari_bank.py
    │   ├── bank_alfalah.py
    │   ├── faisal_bank.py
    │   ├── mcb_bank.py
    │   ├── meezan_bank.py
    │   ├── ubl_bank.py
    │   └── utils.py
    ├── requirements.txt
    ├── run_backend.bat
    ├── run_backend.sh
    ├── run_frontend.bat
    ├── run_frontend.sh
    └── STRUCTURE_FLOW_README.md
```

## Adding a new bank parser

1. Add a new parser module in `tax-automation-app/parsers/`.
2. Implement the parser entrypoint `parse_statement(pdf_bytes)` or `parse_statement(file)`.
3. Register it in `tax-automation-app/backend/config.py` with a new `BankConfig` entry.

## Requirements

- Python 3.10+
- Streamlit
- FastAPI
- Uvicorn
- pdfplumber
- openpyxl
- requests

## Notes

- The frontend talks to the backend API by default at `http://127.0.0.1:8000`.
- If the backend is not running, the Streamlit UI will show an error.

## License

Internal project documentation.
