# Project Structure Map

This repository is a local/internal PDF-to-Excel conversion tool for Pakistani bank statements. Its current architecture is split into:

- a Streamlit frontend for uploading PDFs and downloading Excel files
- a FastAPI backend for parsing and returning workbook data
- a set of bank-specific parsers that extract metadata and transactions from PDF statements
- a shared Excel writer that generates the final workbook with three sheets

The important design point is that this project is currently request/response based. There is no persistent database, no authentication layer, and no background job queue. Parsing happens on demand when a file is uploaded.

---

## 1. High-level purpose

The app accepts one or more bank statement PDFs, identifies the bank, parses the statement into structured transaction data, and returns an Excel workbook with:

- Account Info sheet
- Transactions sheet
- Summary sheet with analytics

The core workflow is:

1. User uploads PDF(s) in the Streamlit UI
2. Frontend sends files to the backend API
3. Backend selects the correct parser for the chosen bank
4. Parser extracts metadata and transactions from the PDF
5. Excel writer builds the workbook
6. Backend returns the workbook as base64 data
7. Frontend decodes it and offers a download button

---

## 2. Repository layout

```text
tax-automation-app/
├── backend/
│   ├── __init__.py
│   ├── config.py
│   ├── main.py
│   └── schemas.py
├── frontend/
│   └── app.py
├── parsers/
│   ├── __init__.py
│   ├── askari_bank.py
│   ├── bank_alfalah.py
│   ├── faisal_bank.py
│   ├── mcb_bank.py
│   ├── meezan_bank.py
│   ├── models.py
│   ├── ubl_bank.py
│   └── utils.py
├── excel_writer.py
├── README.md
├── requirements.txt
├── run_backend.bat
├── run_backend.sh
├── run_frontend.bat
├── run_frontend.sh
└── STRUCTURE_FLOW.md
```

---

## 3. Component responsibilities

### 3.1 Frontend

File: frontend/app.py

Responsibilities:
- Provides the Streamlit UI
- Lets the user select a bank from a sidebar dropdown
- Lets the user upload one or more PDF files
- Calls the backend API for each uploaded file
- Displays conversion results and provides Excel downloads

Key behavior:
- Reads the backend URL from the BACKEND_URL environment variable
- Defaults to http://127.0.0.1:8000
- Uses requests to call the backend endpoints
- Stores results in Streamlit session state

### 3.2 Backend

Files:
- backend/main.py
- backend/config.py
- backend/schemas.py

Responsibilities:
- Exposes the API surface for the app
- Validates input files and bank selection
- Chooses the correct parser based on the bank key
- Parses the PDF into structured data
- Builds the Excel workbook using the shared writer
- Returns a JSON response containing metadata and base64-encoded Excel bytes

Important endpoints:
- GET /health: health check
- GET /banks: returns supported banks and descriptions
- POST /convert: accepts a PDF upload and returns conversion result

### 3.3 Parser layer

Files:
- parsers/*.py
- parsers/models.py
- parsers/utils.py

Responsibilities:
- Extract account metadata from PDF statements
- Extract transactions from the statement ledger
- Return structured data using the shared dataclasses

Important conventions:
- Each parser exposes a parse_statement(...) entrypoint
- Most parsers work by reading PDF words or extracted table structures
- The expected return shape is:
  - Metadata object
  - list of Transaction objects

Shared model definitions:
- Metadata contains account title, account number, IBAN, branch, dates, balances, and other summary fields
- Transaction contains date, description, cheque/instruction number, debit, credit, and balance

### 3.4 Excel generation

File: excel_writer.py

Responsibilities:
- Creates an openpyxl workbook
- Writes three sheets:
  - Account Info
  - Transactions
  - Summary
- Applies formatting, filters, freeze panes, and styling
- Produces monthly and category-based analytics

This layer is intentionally separate from the parsers so bank-specific parsing logic does not need to know anything about Excel formatting.

---

## 4. Request flow and data flow

### End-to-end flow

```text
User
  -> Streamlit frontend
  -> POST /convert?bank=<bank_key>
  -> FastAPI backend
  -> backend.config selects parser
  -> parser parses PDF bytes
  -> returns Metadata + Transaction list
  -> excel_writer creates workbook
  -> backend returns JSON with base64 Excel payload
  -> frontend shows download button
```

### Detailed flow

1. The frontend calls GET /banks to load the list of supported banks.
2. The user uploads one or more PDFs and clicks Convert.
3. The frontend sends each file to POST /convert with the selected bank key.
4. The backend validates that the bank exists and the file is a PDF.
5. The backend reads the PDF bytes and passes them to the selected parser.
6. The parser returns structured data.
7. The Excel writer converts that data into a workbook.
8. The workbook is encoded to base64 and included in the API response.
9. The frontend decodes the payload and makes it available for download.

---

## 5. Supported bank parsers

The current bank registry is defined in backend/config.py.

Supported banks:
- Bank Alfalah
- Meezan Bank
- UBL (United Bank Limited)
- Faisal Bank
- Askari Bank
- MCB Bank

Parser strategies vary by bank:
- Some parsers rely on word-level extraction and column classification
- Some use table extraction when the PDF contains ruled tables
- The parser implementations are bank-specific and isolated from the rest of the application

---

## 6. Data contracts

### 6.1 Metadata

The Metadata dataclass in parsers/models.py represents account-level information such as:
- account title
- account number
- IBAN
- registered address
- branch
- currency
- statement dates
- opening/closing balance
- total pages

### 6.2 Transaction

The Transaction dataclass represents one ledger row with:
- date
- description
- cheque/instruction number
- debit amount
- credit amount
- balance amount

### 6.3 API response schema

The backend schemas are defined in backend/schemas.py.

The conversion response includes:
- filename
- output_name
- account_title
- from_date
- to_date
- transaction_count
- total_debit
- total_credit
- preview of the first 10 transactions
- excel_base64

---

## 7. Configuration and environment

### 7.1 Frontend configuration

The frontend uses a backend URL from the BACKEND_URL environment variable:
- default: http://127.0.0.1:8000

### 7.2 Backend configuration

The backend bank registry lives in backend/config.py.

This is the central registry that maps bank keys to:
- display name
- description
- parser function

If a bank is added, it must be registered here so the API can discover it.

### 7.3 Current state of persistence

There is no database layer in the current implementation.

This means:
- no persistent storage of uploaded files
- no saved conversion history
- no user accounts or sessions
- no long-running job system

The system is essentially a local-processing tool that handles one conversion request at a time.

---

## 8. Extension points for future work

### Add a new bank parser

1. Create a new module in parsers/, for example parsers/your_bank.py
2. Implement a parse_statement(...) function
3. Return a Metadata object and a list of Transaction objects
4. Register the parser in backend/config.py
5. The frontend will automatically expose it through the bank dropdown

### Change the Excel output

Modify excel_writer.py if you want to:
- add new sheets
- change column names
- change formatting
- add new analytics sections

### Change the API contract

Edit backend/schemas.py and backend/main.py if you want to:
- add more metadata to the response
- include warnings or parse diagnostics
- change the shape of the preview payload

### Change the UI

Edit frontend/app.py if you want to:
- redesign the interface
- add more upload controls
- change the result display
- add batch download behavior

---

## 9. Important implementation notes for future AI agents

- The backend and frontend are intentionally decoupled. The UI should not directly import parser code.
- The parser layer should remain bank-specific and isolated from the UI.
- The Excel writer should remain generic. It should consume parsed data, not perform PDF logic.
- The most important shared contracts are:
  - Metadata and Transaction in parsers/models.py
  - BankConfig and API schemas in backend/config.py and backend/schemas.py
- Balance validation is an important correctness check for parsers. A parser should ideally ensure that opening balance + credits - debits equals closing balance.
- The project is currently designed for local/internal use rather than cloud deployment or multi-user support.

---

## 10. Quick mental model

If you need to understand or modify the project quickly, think of it in this order:

- frontend/app.py: where users interact
- backend/main.py: where requests are handled
- backend/config.py: where banks are registered
- parsers/*.py: where PDF data is extracted
- parsers/models.py: where parsed data is shaped
- excel_writer.py: where parsed data becomes Excel

In short: the app is a pipeline of PDF -> parsed statement data -> Excel workbook, with a thin UI and API wrapper around it.
