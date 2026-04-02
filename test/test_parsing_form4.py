from scraping import parse_sec_header, parse_primary_document
from models import OwnerData, CompanyData, PrimaryDocument, FilingData
from datetime import datetime


RESOURCE_PATH = 'test/resources/form4_full.txt'


def load_form4():
    with open(RESOURCE_PATH, 'r') as f:
        return f.read()


def test_parse_sec_header():
    text_data = load_form4().split('</SEC-HEADER>')[0]
    result = parse_sec_header(text_data)

    owner = OwnerData(**result['owner'])
    assert owner.company_conformed_name == 'Turner John M JR'
    assert owner.cik == '0001319060'
    assert owner.organization_name == ''

    company = CompanyData(**result['company'])
    assert company.company_conformed_name == 'SOUTHERN CO'
    assert company.cik == '0000092122'
    assert company.standard_industrial_classification == 'ELECTRIC SERVICES [4911]'
    assert company.organization_name == '01 Energy & Transportation'


def test_parse_primary_document():
    text_data = load_form4().split('</SEC-HEADER>')[1]
    result = parse_primary_document(text_data)

    assert result['trading_symbol'] == 'SO'
    assert result['owner_relationship'] == 'director'
    assert result['non_derivative_transactions'] == []
    assert result['derivative_transactions'] == []
    assert len(result['footnotes']) == 3
    assert 'deferred stock unit' in result['footnotes'][0].lower()
    assert result['has_direct_equivalent_control'] is False


def test_full_filing_data():
    raw = load_form4()
    text_data = raw.split('</SEC-HEADER>')
    header = parse_sec_header(text_data[0])
    primary_doc = parse_primary_document(text_data[1])
    primary_doc['data_url'] = 'https://www.sec.gov/test'

    filing = FilingData(
        owner=header['owner'],
        company=header['company'],
        primary_document=primary_doc,
        accepted_date=datetime(2026, 4, 2, 15, 41, 40),
    )

    assert filing.company_name == 'SOUTHERN CO'
    assert filing.owner.company_conformed_name == 'Turner John M JR'
    assert filing.primary_document.trading_symbol == 'SO'
    assert filing.primary_document.owner_relationship == 'director'
    assert len(filing.primary_document.footnotes) == 3
