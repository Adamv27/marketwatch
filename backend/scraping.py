import requests
import xmltodict
import re
from bs4 import BeautifulSoup
from backend.models import RecentFilingEntry, FilingData
from backend.utils import wrap_as_list_or_return_list
from datetime import datetime
from config import config


# SEC requires a user agent with company-specific information
SEC_HEADERS = {
    'User-Agent': 'MarketWatch/1.0 (jakel77@yahoo.com)',
    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
    'Accept-Language': 'en-US,en;q=0.5',
    'Accept-Encoding': 'gzip, deflate',
    'Connection': 'keep-alive',
}


class FilingFetchError(Exception):
    """SEC did not return the filing (rate limit, not yet available, outage). Worth retrying."""


def parse_filings_into_entries(filing_table: BeautifulSoup) -> list[RecentFilingEntry]:
    recent_filings = []
    seen_accession_numbers = set()
    rows = filing_table.find_all('tr')
    for index in range(2, len(rows), 2):
        row = rows[index]
        cells = row.find_all('td')

        form_type = cells[0].text.strip()

        if form_type != '4':
            continue

        data_endpoints = cells[1].find_all('a')
        text_data_endpoint = data_endpoints[1]['href']
        text_data_url = f'https://www.sec.gov{text_data_endpoint}'

        accession_number = text_data_url.split('/')[-1]
        if accession_number in seen_accession_numbers:
            continue
        seen_accession_numbers.add(accession_number)

        accepted_date = cells[3].text.strip()

        input_dict = {
            'form_type': form_type,
            'data_url': text_data_url,
            'accepted_date': accepted_date,
        }

        recent_filings.append(RecentFilingEntry(**input_dict))

    return recent_filings


def get_recent_filings(count: int = 100) -> list[RecentFilingEntry]:
    url = f'https://www.sec.gov/cgi-bin/browse-edgar?company=&CIK=&type=4&owner=only&count={count}&action=getcurrent'
     
    response = requests.get(url, headers=SEC_HEADERS, timeout=config.SEC_REQUEST_TIMEOUT)
    soup = BeautifulSoup(response.text, 'html.parser')

    tables = soup.find_all('table')

    filing_table = tables[-2]
    recent_filings = parse_filings_into_entries(filing_table)
    
    return recent_filings


def parse_sec_header(text_data: str) -> dict:
    owner_data = {}
    company_data = {}
    current_section = None

    for line in text_data.split('\n'):
        stripped = line.strip()

        if 'OWNER DATA:' in stripped:
            current_section = 'owner'
        elif 'COMPANY DATA:' in stripped:
            current_section = 'company'

        if current_section is None:
            continue

        target = owner_data if current_section == 'owner' else company_data

        if 'COMPANY CONFORMED NAME:' in stripped:
            target['company_conformed_name'] = stripped.split('COMPANY CONFORMED NAME:')[1].strip()
        elif 'CENTRAL INDEX KEY:' in stripped:
            target['cik'] = stripped.split('CENTRAL INDEX KEY:')[1].strip()
        elif 'STANDARD INDUSTRIAL CLASSIFICATION:' in stripped:
            target['standard_industrial_classification'] = stripped.split('STANDARD INDUSTRIAL CLASSIFICATION:')[1].strip()
        elif 'ORGANIZATION NAME:' in stripped:
            target['organization_name'] = stripped.split('ORGANIZATION NAME:')[1].strip()

    return {
        'owner': owner_data,
        'company': company_data,
    }


def parse_reporting_owner_relationship(xml_dict: dict | list) -> str:
    # Handle potential multiple reporting owners0
    if type(xml_dict) == list:
        xml_dict = xml_dict[0]

    relationship_data = xml_dict['reportingOwnerRelationship']
    relationships = ['isOfficer', 'isDirector', 'isTenPercentOwner', 'isOther']

    for relationship in relationships:
        if relationship in relationship_data and relationship_data[relationship] in ['1', 'true', 'True']:
            match relationship:
                case 'isOfficer':
                    return normalize_officer_titles(relationship_data.get('officerTitle', '').lower())
                case 'isDirector' | 'isTenPercentOwner' | 'isOther':
                    return relationship.split('is')[1].lower()

    return 'unknown' 
        
#title could be 'Chief Financial Officer' or 'ceo' or 'Cheif Executive Officer' etc
def normalize_officer_titles(title:str) -> str:
    title = title.lower().strip()

    if 'chief executive officer' in title or 'ceo' in title:
        return 'ceo'
    if 'chief financial officer' in title or 'cfo' in title:
        return 'cfo'
    if 'chief operating officer' in title or 'coo' in title:
        return 'coo'
    if 'chief technology officer' in title or 'cto' in title:
        return 'cto'
    if title.startswith('vp') or 'vice president' in title:
        return 'vp'
    if 'president' in title:
        return 'president'
    return title



def extract_footnote_ids(xml_dict: dict | list) -> list[str]:
    ids = []
    if isinstance(xml_dict, list):
        for item in xml_dict:
            ids.extend(extract_footnote_ids(item))
    elif isinstance(xml_dict, dict):
        for key, value in xml_dict.items():
            if key == 'footnoteId':
                refs = wrap_as_list_or_return_list(value)
                for ref in refs:
                    ids.append(ref['@id'])
            elif isinstance(value, (dict, list)):
                ids.extend(extract_footnote_ids(value))
    return ids


def parse_non_derivative_transaction(xml_dict: dict) -> dict:
    transaction = {}

    transaction['security_title'] = xml_dict['securityTitle']['value']
    transaction['transaction_date'] = xml_dict['transactionDate']['value']
    transaction['transaction_code'] = xml_dict['transactionCoding']['transactionCode']
    transaction['is_equity_swap'] = xml_dict['transactionCoding']['equitySwapInvolved']
    transaction['transaction_shares'] = xml_dict['transactionAmounts']['transactionShares']['value']

    transaction['transaction_price_per_share'] = 0.0
    transaction_price_per_share = xml_dict['transactionAmounts']['transactionPricePerShare']
    if 'value' in transaction_price_per_share:
        transaction['transaction_price_per_share'] = transaction_price_per_share['value']

    transaction['transaction_aquired_disposed_code'] = xml_dict['transactionAmounts']['transactionAcquiredDisposedCode']['value']
    transaction['shares_owned_following_transaction'] = 0.0 
    post_transaction_amounts = xml_dict['postTransactionAmounts']
    if 'sharesOwnedFollowingTransaction' in post_transaction_amounts:
        transaction['shares_owned_following_transaction'] = post_transaction_amounts['sharesOwnedFollowingTransaction']['value']
    elif 'valueOwnedFollowingTransaction' in post_transaction_amounts:
        transaction['shares_owned_following_transaction'] = post_transaction_amounts['valueOwnedFollowingTransaction']['value']
    
    transaction['ownership_nature'] = xml_dict['ownershipNature']['directOrIndirectOwnership']['value']
    transaction['footnote_ids'] = extract_footnote_ids(xml_dict)

    return transaction


def parse_derivative_transaction(xml_dict: dict) -> dict:
    transaction = {}

    transaction['security_title'] = xml_dict['securityTitle']['value']
    transaction['conversion_or_exercise_price'] = None
    if 'value' in xml_dict.get('conversionOrExercisePrice', {}):
        transaction['conversion_or_exercise_price'] = xml_dict['conversionOrExercisePrice']['value']
    transaction['transaction_date'] = xml_dict['transactionDate']['value']
    transaction['transaction_code'] = xml_dict['transactionCoding']['transactionCode']
    transaction['is_equity_swap'] = xml_dict['transactionCoding']['equitySwapInvolved']
    transaction['transaction_price_per_share'] = 0.0
    transaction_price_per_share = xml_dict['transactionAmounts']['transactionPricePerShare']
    if 'value' in transaction_price_per_share:
        transaction['transaction_price_per_share'] = transaction_price_per_share['value']
    transaction['transaction_shares'] = xml_dict['transactionAmounts']['transactionShares']['value']
    transaction['transaction_aquired_disposed_code'] = xml_dict['transactionAmounts']['transactionAcquiredDisposedCode']['value']
    transaction['expiration_date'] = None
    if 'value' in xml_dict.get('expirationDate', {}):
        transaction['expiration_date'] = xml_dict['expirationDate']['value']
    transaction['underlying_security_title'] = xml_dict['underlyingSecurity']['underlyingSecurityTitle']['value']
    transaction['underlying_security_shares'] = xml_dict['underlyingSecurity']['underlyingSecurityShares']['value']
    transaction['shares_owned_following_transaction'] = xml_dict['postTransactionAmounts']['sharesOwnedFollowingTransaction']['value']
    transaction['ownership_nature'] = xml_dict['ownershipNature']['directOrIndirectOwnership']['value']
    transaction['footnote_ids'] = extract_footnote_ids(xml_dict)

    return transaction


def parse_transaction_table(xml_dict: dict, transaction_type: str) -> dict:
    transactions = []

    transaction_xml = wrap_as_list_or_return_list(xml_dict[transaction_type])
    for transaction in transaction_xml:
        parsed_transaction = (
            parse_non_derivative_transaction(transaction)
            if transaction_type == 'nonDerivativeTransaction'
            else parse_derivative_transaction(transaction)
        ) 

        transactions.append(parsed_transaction)
    
    return transactions


def has_direct_equivalent_control(footnotes: dict[str, str]) -> bool:
    control_phrases = [
        r"sole power to vote",
        r"sole power to dispose",
        r"sole voting and dispositive power",
        r"has the sole power to vote and dispose",
        r"beneficially owned by .* and indirectly by",
    ]

    for footnote in footnotes.values():
        for phrase in control_phrases:
            if re.search(phrase, footnote):
                return True
    return False


def parse_primary_document(text_data: str) -> dict:
    primary_document = {}

    xml = text_data.split('<XML>')[1].split('</XML>')[0]
    xml = xml.lstrip()
    xml_dict = xmltodict.parse(xml)

    xml_dict = xml_dict['ownershipDocument']

    primary_document['trading_symbol'] = xml_dict['issuer']['issuerTradingSymbol']

    reporting_owner = xml_dict['reportingOwner']
    multiple_reporting_owners = type(reporting_owner) == list

    primary_document['owner_relationship'] = parse_reporting_owner_relationship(reporting_owner)

    primary_document['non_derivative_transactions'] = []
    if 'nonDerivativeTable' in xml_dict and xml_dict['nonDerivativeTable'] is not None:
        if 'nonDerivativeTransaction' in xml_dict['nonDerivativeTable']:
            primary_document['non_derivative_transactions'] = parse_transaction_table(xml_dict['nonDerivativeTable'], 'nonDerivativeTransaction')

    primary_document['derivative_transactions'] = []


    primary_document['footnotes'] = {}
    if 'footnotes' in xml_dict and xml_dict['footnotes'] is not None:
        footnotes = wrap_as_list_or_return_list(xml_dict['footnotes']['footnote'])
        for footnote in footnotes:
            primary_document['footnotes'][footnote['@id']] = footnote['#text']

    primary_document['has_direct_equivalent_control'] = False
    if multiple_reporting_owners:
        primary_document['has_direct_equivalent_control'] = has_direct_equivalent_control(primary_document['footnotes'])

    return primary_document


def fetch_filing_text(url: str) -> str:
    try:
        response = requests.get(url, headers=SEC_HEADERS, timeout=config.SEC_REQUEST_TIMEOUT)
    except requests.RequestException as e:
        raise FilingFetchError(f'request failed: {e}') from e

    # SEC can answer with an HTML error page instead of the filing, so check the body too.
    if not response.ok or '</SEC-HEADER>' not in response.text:
        raise FilingFetchError(f'HTTP {response.status_code}, not a filing: {response.text[:200]!r}')

    return response.text


def get_filing_data(filing_entry: RecentFilingEntry) -> FilingData:
    text_data = fetch_filing_text(filing_entry.data_url).split('</SEC-HEADER>')
    input_dict = parse_sec_header(text_data[0])
    input_dict['primary_document'] = parse_primary_document(text_data[1])
    input_dict['primary_document']['data_url'] = filing_entry.data_url
    input_dict['accepted_date'] = datetime.strptime(filing_entry.accepted_date, '%Y-%m-%d%H:%M:%S')

    return FilingData(**input_dict)
