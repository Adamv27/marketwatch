from pydantic import BaseModel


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
    standard_industrial_classification: str
    organization_name: str
    cik: str


class PrimaryDocument(BaseModel):
    owner_relationship: str 


class FilingData(BaseModel):
    owner: OwnerData
    company: CompanyData
    primary_document: PrimaryDocument

