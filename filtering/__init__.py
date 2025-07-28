from models import FilingData


def filter_transaction_codes(filing_data: FilingData) -> bool:
    allowed_transaction_codes = {'P', 'S'}

    transaction_codes = [transaction.transaction_code for transaction in filing_data.primary_document.non_derivative_transactions]

    any_allowed_transaction_codes = any(
        code in allowed_transaction_codes
        for code in transaction_codes 
    )

    if not any_allowed_transaction_codes:
        print(f'{filing_data.company_name} has no allowed transaction codes')
        print(f'\tCodes: {', '.join(transaction_codes)}')
        return False
    return True

def filter_significant_transactions(filing_data: FilingData) -> bool:
    min_transaction_value = 100_000

    for transaction in filing_data.primary_document.non_derivative_transactions:
        value = transaction.transaction_shares * transaction.transaction_price_per_share
        if value >= min_transaction_value:
            return True
    return False


def is_direct_ownership(filing_data: FilingData) -> bool:
    if filing_data.primary_document.has_direct_equivalent_control:
        return True
    return filing_data.primary_document.owner_relationship == 'D'


def contains_non_derivative_transaction(filing_data: FilingData) -> bool:
    if not filing_data.primary_document.non_derivative_transactions:
        print(f'{filing_data.company_name} has no non-derivative transactions.')
        return False
    return True


def is_not_10b5_1(filing_data: FilingData) -> bool:
    for footnote in filing_data.primary_document.footnotes:
        if '10b5-1' in footnote.lower():
            print(f'{filing_data.company_name} is a 10b5-1')
            return False
    return True


def should_store_filing(filing_data: FilingData) -> bool:
    filters = [
        contains_non_derivative_transaction,
        filter_transaction_codes,
        filter_significant_transactions,
        is_direct_ownership,
        is_not_10b5_1,
    ]

    for filter in filters:
        if not filter(filing_data):
            return False
    return True 