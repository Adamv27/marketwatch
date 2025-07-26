import requests
import xmltodict
from bs4 import BeautifulSoup
from models import RecentFilingEntry, FilingData
from lib import wrap_as_list_or_return_list


# SEC requires a user agent with company-specific information
SEC_HEADERS = {
    'User-Agent': 'MarketWatch/1.0 (jakel77@yahoo.com)',
    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
    'Accept-Language': 'en-US,en;q=0.5',
    'Accept-Encoding': 'gzip, deflate',
    'Connection': 'keep-alive',
}


def parse_filings_into_entries(filing_table: BeautifulSoup) -> list[RecentFilingEntry]:
    recent_filings = []
    rows = filing_table.find_all('tr')
    for index in range(2, len(rows), 2):
        row = rows[index]
        cells = row.find_all('td')

        form_type = cells[0].text.strip()
        data_endpoints = cells[1].find_all('a')
        text_data_endpoint = data_endpoints[1]['href']
        text_data_url = f'https://www.sec.gov{text_data_endpoint}'
        accepted_date = cells[3].text.strip()

        input_dict = {
            'form_type': form_type,
            'data_url': text_data_url,
            'accepted_date': accepted_date,
        }

        recent_filings.append(RecentFilingEntry(**input_dict))

    return recent_filings


def get_recent_filings() -> list[RecentFilingEntry]:
    url = 'https://www.sec.gov/cgi-bin/browse-edgar?action=getcurrent'
     
    response = requests.get(url, headers=SEC_HEADERS)
    soup = BeautifulSoup(response.text, 'html.parser')

    tables = soup.find_all('table')

    filing_table = tables[-2]
    recent_filings = parse_filings_into_entries(filing_table)
    
    return recent_filings


def parse_sec_header(text_data: str) -> dict:
    owner_data = {}
    company_data = {}
    lines = text_data.split('\n')

    for index, line in enumerate(lines):
        if 'OWNER DATA:' in line:
            owner_data['company_conformed_name'] = lines[index + 1].split(':')[1].strip()
            owner_data['cik'] = lines[index + 2].split(':')[1].strip()
            owner_data['organization_name'] = lines[index + 3].split(':')[1].strip()
        elif 'COMPANY DATA:' in line:
            company_data['company_conformed_name'] = lines[index + 1].split(':')[1].strip()
            company_data['cik'] = lines[index + 2].split(':')[1].strip()
            company_data['standard_industrial_classification'] = lines[index + 3].split(':')[1].strip()
            company_data['organization_name'] = lines[index + 4].split(':')[1].strip()

    return {
        'owner': owner_data,
        'company': company_data,
    }


def parse_reporting_owner_relationship(text_data: str) -> str:
    relationship_data = text_data['reportingOwnerRelationship']
    relationships = ['isDirector', 'isOfficer', 'isTenPercentOwner', 'isOther']

    owner_relationship = None
    for relationship in relationships:
        if relationship_data[relationship] == '1':
            owner_relationship = relationship

    match owner_relationship:
        case 'isDirector' | 'isTenPercentOwner' | 'isOther':
            return owner_relationship.split('is')[1].lower()
        case 'isOfficer':
            return relationship_data['officerTitle'].lower()


def parse_non_derivative_transaction(text_data: str) -> dict:
    transaction = {}

    transaction['security_title'] = text_data['securityTitle']['value']
    transaction['transaction_date'] = text_data['transactionDate']['value']
    transaction['transaction_code'] = text_data['transactionCoding']['transactionCode']
    transaction['is_equity_swap'] = text_data['transactionCoding']['equitySwapInvolved']
    transaction['transaction_shares'] = text_data['transactionAmounts']['transactionShares']['value']
    transaction['transaction_price_per_share'] = text_data['transactionAmounts']['transactionPricePerShare']['value']
    transaction['shares_owned_following_transaction'] = text_data['postTransactionAmounts']['sharesOwnedFollowingTransaction']['value']
    transaction['ownership_nature'] = text_data['ownershipNature']['directOrIndirectOwnership']['value']

    return transaction


def parse_primary_document(text_data: str) -> dict:
    primary_document = {}

    xml = text_data.split('<XML>')[1].split('</XML>')[0]
    xml = xml.lstrip()
    xml_dict = xmltodict.parse(xml)

    xml_dict = xml_dict['ownershipDocument']

    primary_document['trading_symbol'] = xml_dict['issuer']['issuerTradingSymbol']
    primary_document['owner_relationship'] = parse_reporting_owner_relationship(xml_dict['reportingOwner'])

    primary_document['non_derivative_transactions'] = []
    non_derivative_transactions = xml_dict['nonDerivativeTable']['nonDerivativeTransaction']
    non_derivative_transactions = wrap_as_list_or_return_list(non_derivative_transactions)

    for transaction in non_derivative_transactions:
        transaction = parse_non_derivative_transaction(transaction)
        primary_document['non_derivative_transactions'].append(transaction)

    primary_document['derivative_transactions'] = []

    return primary_document


def get_filing_data(filing_entry: RecentFilingEntry) -> FilingData:
    response = requests.get(filing_entry.data_url, headers=SEC_HEADERS)
    
    text_data = response.text.split('</SEC-HEADER>')
    input_dict = parse_sec_header(text_data[0])
    input_dict['primary_document'] = parse_primary_document(text_data[1])

    return FilingData(**input_dict)