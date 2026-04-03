from pydantic import BaseModel
from datetime import datetime


class RecentFilingEntry(BaseModel):
    form_type: str
    data_url: str
    accepted_date: str


class OwnerData(BaseModel):
    company_conformed_name: str
    cik: str
    organization_name: str


class CompanyData(BaseModel):
    company_conformed_name: str
    standard_industrial_classification: str = ''
    organization_name: str
    cik: str


class NonDerivativeTransaction(BaseModel):
    security_title: str
    transaction_date: str
    transaction_code: str
    is_equity_swap: bool
    transaction_shares: float
    transaction_price_per_share: float
    transaction_aquired_disposed_code: str
    shares_owned_following_transaction: float
    ownership_nature: str # Direct or indirect
    footnote_ids: list[str] = []


class DerivativeTransaction(BaseModel):
    security_title: str
    conversion_or_exercise_price: float # Strike price of the option
    transaction_date: str
    transaction_code: str
    is_equity_swap: bool
    transaction_price_per_share: float # What insider paid today to get the derivative
    transaction_shares: float# How many derivative securities were granted/acquired/disposed
    transaction_aquired_disposed_code: str
    expiration_date: str
    underlying_security_title: str
    underlying_security_shares: float # How many common shares this option could convert into
    shares_owned_following_transaction: float
    ownership_nature: str # Direct or indirect
    footnote_ids: list[str] = []


class PrimaryDocument(BaseModel):
    owner_relationship: str
    trading_symbol: str
    non_derivative_transactions: list[NonDerivativeTransaction]
    derivative_transactions: list[DerivativeTransaction]
    footnotes: dict[str, str]
    has_direct_equivalent_control: bool
    data_url: str


class FilingData(BaseModel):
    owner: OwnerData
    company: CompanyData
    primary_document: PrimaryDocument
    company_name: str = ''
    accepted_date: datetime

    def model_post_init(self, __context):
        self.company_name = self.company.company_conformed_name

