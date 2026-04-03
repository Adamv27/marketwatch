from backend.scraping import parse_sec_header, parse_primary_document
from backend.models import OwnerData, CompanyData, PrimaryDocument, FilingData, NonDerivativeTransaction
from datetime import datetime


def load_form4(path):
    with open(path, 'r') as f:
        return f.read()


def test_parse_sec_header():
    text_data = load_form4('test/resources/form4_full.txt').split('</SEC-HEADER>')[0]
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
    text_data = load_form4('test/resources/form4_full.txt').split('</SEC-HEADER>')[1]
    result = parse_primary_document(text_data)

    assert result['trading_symbol'] == 'SO'
    assert result['owner_relationship'] == 'director'
    assert result['non_derivative_transactions'] == []
    assert result['derivative_transactions'] == []
    assert len(result['footnotes']) == 3
    assert 'F1' in result['footnotes']
    assert 'deferred stock unit' in result['footnotes']['F1'].lower()
    assert result['has_direct_equivalent_control'] is False


def test_full_filing_data():
    raw = load_form4('test/resources/form4_full.txt')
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


def test_non_derivative_filing():
    raw = load_form4('test/resources/form4_non_derivative.txt')
    text_data = raw.split('</SEC-HEADER>')
    header = parse_sec_header(text_data[0])
    primary_doc = parse_primary_document(text_data[1])
    primary_doc['data_url'] = 'https://www.sec.gov/test'

    owner = OwnerData(**header['owner'])
    assert owner.company_conformed_name == 'Worley Matthew Eugene'
    assert owner.cik == '0002090481'

    company = CompanyData(**header['company'])
    assert company.company_conformed_name == 'Cliffwater Corporate Lending Fund'
    assert company.cik == '0001735964'

    assert primary_doc['trading_symbol'] == 'CCLFX'
    assert primary_doc['owner_relationship'] == 'director'
    assert primary_doc['derivative_transactions'] == []
    assert primary_doc['footnotes'] == {}
    assert len(primary_doc['non_derivative_transactions']) == 1

    txn = NonDerivativeTransaction(**primary_doc['non_derivative_transactions'][0])
    assert txn.security_title == 'Class I Shares'
    assert txn.transaction_date == '2026-04-01'
    assert txn.transaction_code == 'P'
    assert txn.is_equity_swap == False
    assert txn.transaction_shares == 28462.998
    assert txn.transaction_price_per_share == 10.54
    assert txn.transaction_aquired_disposed_code == 'A'
    assert txn.shares_owned_following_transaction == 28462.998
    assert txn.ownership_nature == 'D'

    filing = FilingData(
        owner=header['owner'],
        company=header['company'],
        primary_document=primary_doc,
        accepted_date=datetime(2026, 4, 2, 15, 39, 36),
    )

    assert filing.company_name == 'Cliffwater Corporate Lending Fund'
