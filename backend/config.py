from dataclasses import dataclass
from typing import Callable

from parsers.askari_bank import parse_statement as parse_askari
from parsers.bank_alfalah import parse_statement as parse_alfalah
from parsers.faisal_bank import parse_statement as parse_faisal
from parsers.mcb_bank import parse_statement as parse_mcb
from parsers.meezan_bank import parse_statement as parse_meezan
from parsers.ubl_bank import parse_statement as parse_ubl


@dataclass
class BankConfig:
    key: str
    display_name: str
    description: str
    parser: Callable


SUPPORTED_BANKS: dict[str, BankConfig] = {
    "bank_alfalah": BankConfig(
        key="bank_alfalah",
        display_name="Bank Alfalah",
        description="Supports 'Statement Of Account' PDFs from Bank Alfalah.",
        parser=parse_alfalah,
    ),
    "meezan_bank": BankConfig(
        key="meezan_bank",
        display_name="Meezan Bank",
        description="Supports 'Account Statement' PDFs from Meezan Bank.",
        parser=parse_meezan,
    ),
    "ubl_bank": BankConfig(
        key="ubl_bank",
        display_name="UBL (United Bank)",
        description="Supports 'Account Statement' PDFs from United Bank Limited.",
        parser=parse_ubl,
    ),
    "faisal_bank": BankConfig(
        key="faisal_bank",
        display_name="Faisal Bank",
        description="Supports 'Account Statement' PDFs from Faysal Bank Limited.",
        parser=parse_faisal,
    ),
    "askari_bank": BankConfig(
        key="askari_bank",
        display_name="Askari Bank",
        description="Supports 'iNet Account Statement' PDFs from Askari Bank.",
        parser=parse_askari,
    ),
    "mcb_bank": BankConfig(
        key="mcb_bank",
        display_name="MCB Bank",
        description="Supports 'Account Statement' PDFs from MCB Bank.",
        parser=parse_mcb,
    ),
}


def get_bank(key: str) -> BankConfig | None:
    return SUPPORTED_BANKS.get(key)