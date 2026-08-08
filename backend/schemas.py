from typing import Optional

from pydantic import BaseModel


class BankInfo(BaseModel):
    key: str
    display_name: str
    description: str


class TransactionPreview(BaseModel):
    date: str
    description: str
    debit: Optional[float] = None
    credit: Optional[float] = None
    balance: Optional[float] = None


class ConvertResponse(BaseModel):
    filename: str
    output_name: str
    account_title: str
    from_date: str
    to_date: str
    transaction_count: int
    total_debit: float
    total_credit: float
    preview: list[TransactionPreview]
    excel_base64: str