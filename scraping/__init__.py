from ast import parse
import requests
import xmltodict
from bs4 import BeautifulSoup
from models import RecentFilingEntry, FilingData
from utils import wrap_as_list_or_return_list
from filters import filter_form_type, filter_significant_transactions, filter_transaction_codes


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
        #filter out form type 
        if not filter_form_type(form_type):
            continue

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


def parse_non_derivative_transaction(xml_dict: str) -> dict:
    transaction = {}

    transaction['security_title'] = xml_dict['securityTitle']['value']
    transaction['transaction_date'] = xml_dict['transactionDate']['value']
    transaction['transaction_code'] = xml_dict['transactionCoding']['transactionCode']
    transaction['is_equity_swap'] = xml_dict['transactionCoding']['equitySwapInvolved']
    transaction['transaction_shares'] = xml_dict['transactionAmounts']['transactionShares']['value']
    transaction['transaction_price_per_share'] = xml_dict['transactionAmounts']['transactionPricePerShare']['value']
    transaction['transaction_aquired_disposed_code'] = xml_dict['transactionAmounts']['transactionAcquiredDisposedCode']['value']
    transaction['shares_owned_following_transaction'] = xml_dict['postTransactionAmounts']['sharesOwnedFollowingTransaction']['value']
    transaction['ownership_nature'] = xml_dict['ownershipNature']['directOrIndirectOwnership']['value']

    return transaction


def parse_derivative_transaction(xml_dict: str) -> dict:
    transaction = {}

    transaction['security_title'] = xml_dict['securityTitle']['value']
    transaction['conversion_or_exercise_price'] = xml_dict['conversionOrExercisePrice']['value']
    transaction['transaction_date'] = xml_dict['transactionDate']['value']
    transaction['transaction_code'] = xml_dict['transactionCoding']['transactionCode']
    transaction['is_equity_swap'] = xml_dict['transactionCoding']['equitySwapInvolved']
    transaction['transaction_price_per_share'] = xml_dict['transactionAmounts']['transactionPricePerShare']['value']
    transaction['transaction_shares'] = xml_dict['transactionAmounts']['transactionShares']['value']
    transaction['transaction_aquired_disposed_code'] = xml_dict['transactionAmounts']['transactionAcquiredDisposedCode']['value']
    transaction['exiration_date'] = xml_dict['transactionAmounts']['expirationDate']['value']
    transaction['underlying_security_title'] = xml_dict['underlyingSecurity']['underlyingSecurityTitle']['value']
    transaction['underlying_security_shares'] = xml_dict['underlyingSecurity']['underlyingSecurityShares']['value']
    transaction['shares_owned_following_transaction'] = xml_dict['postTransactionAmounts']['sharesOwnedFollowingTransaction']['value']
    transaction['ownership_nature'] = xml_dict['ownershipNature']['directOrIndirectOwnership']['value']

    return transaction


def parse_transaction_table(xml_dict: str, transaction_type: str) -> dict:
    transactions = []

    transaction_xml = wrap_as_list_or_return_list(xml_dict[transaction_type])
    for transaction in transaction_xml:
        parsed_transaction = (
            parse_non_derivative_transaction(transaction)
            if transaction_type == 'nonDerivativeTransaction'
            else parse_derivative_transaction(transaction)
        ) 

        tx_code = parsed_transaction['transaction_code']
        shares = parsed_transaction['transaction_shares']
        price = parsed_transaction['transaction_price_per_share']

        if not filter_transaction_codes(tx_code):
            continue

        if not filter_significant_transactions(shares, price):
            continue

        transactions.append(parsed_transaction)
    
    return transactions


def parse_primary_document(text_data: str) -> dict:
    primary_document = {}

    xml = text_data.split('<XML>')[1].split('</XML>')[0]
    xml = xml.lstrip()
    xml_dict = xmltodict.parse(xml)

    xml_dict = xml_dict['ownershipDocument']

    primary_document['trading_symbol'] = xml_dict['issuer']['issuerTradingSymbol']
    primary_document['owner_relationship'] = parse_reporting_owner_relationship(xml_dict['reportingOwner'])

    if 'nonDerivativeTable' in xml_dict:
        primary_document['non_derivative_transactions'] = parse_transaction_table(xml_dict['nonDerivativeTable'], 'nonDerivativeTransaction')

    primary_document['derivative_transactions'] = []

    return primary_document


def get_filing_data(filing_entry: RecentFilingEntry) -> FilingData:
    response = requests.get(filing_entry.data_url, headers=SEC_HEADERS)
    
    text_data = response.text.split('</SEC-HEADER>')
    input_dict = parse_sec_header(text_data[0])
    input_dict['primary_document'] = parse_primary_document(text_data[1])

    return FilingData(**input_dict)