from dataclasses import dataclass
from typing import Optional


@dataclass
class Metadata:
    account_title: str = ""
    account_number: str = ""
    iban: str = ""
    registered_address: str = ""
    nature_of_account: str = ""
    currency: str = ""
    date_of_account_opened: str = ""
    registered_contact: str = ""
    branch: str = ""
    from_date: str = ""
    to_date: str = ""
    opening_balance: float = 0.0
    closing_balance: float = 0.0
    total_pages: int = 0


@dataclass
class Transaction:
    date: str = ""
    description: str = ""
    cheq_inst: str = ""
    debit: Optional[float] = None
    credit: Optional[float] = None
    balance: Optional[float] = None