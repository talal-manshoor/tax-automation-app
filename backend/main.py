import base64
from io import BytesIO
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from backend.config import SUPPORTED_BANKS, get_bank
from backend.schemas import BankInfo, ConvertResponse, TransactionPreview
from output_modules.excel_writer import create_excel

app = FastAPI(title="Bank Statement Parser API")

# Internal LAN tool -- CORS wide open is fine since the backend isn't exposed
# past nginx. Tighten allow_origins if this ever becomes internet-facing.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/banks", response_model=list[BankInfo])
def list_banks():
    return [
        BankInfo(key=b.key, display_name=b.display_name, description=b.description)
        for b in SUPPORTED_BANKS.values()
    ]


@app.post("/convert", response_model=ConvertResponse)
async def convert(bank: str, file: UploadFile = File(...)):
    bank_config = get_bank(bank)
    if bank_config is None:
        raise HTTPException(status_code=400, detail=f"Unknown bank key '{bank}'")

    if not (file.filename or "").lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported")

    pdf_bytes = await file.read()

    try:
        metadata, transactions = bank_config.parser(BytesIO(pdf_bytes))
        excel_bytes = create_excel(metadata, transactions)
    except Exception as e:
        raise HTTPException(status_code=422, detail=f"Failed to parse statement: {e}")

    total_debit = sum(t.debit or 0 for t in transactions)
    total_credit = sum(t.credit or 0 for t in transactions)

    return ConvertResponse(
        filename=file.filename,
        output_name=f"{Path(file.filename).stem}.xlsx",
        account_title=metadata.account_title,
        from_date=metadata.from_date,
        to_date=metadata.to_date,
        transaction_count=len(transactions),
        total_debit=total_debit,
        total_credit=total_credit,
        preview=[
            TransactionPreview(
                date=t.date,
                description=t.description,
                debit=t.debit,
                credit=t.credit,
                balance=t.balance,
            )
            for t in transactions[:10]
        ],
        excel_base64=base64.b64encode(excel_bytes).decode("ascii"),
    )