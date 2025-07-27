from models import FilingData

allowed_form_types = {'4'}

def filter_form_type(filing_data: FilingData) -> bool:
    allowed_form_types = {'4'}
    return filing_data.form_type in allowed_form_types


def filter_transaction_codes(filing_data: FilingData) -> bool:
    allowed_transaction_codes = {'P', 'S'}

    return any(
        transaction.transaction_code in allowed_transaction_codes
        for transaction in filing_data.primary_document.non_derivative_transactions
    )


def filter_significant_transactions(filing_data: FilingData) -> bool:
    min_transaction_value = 100_000

    for transaction in filing_data.primary_document.non_derivative_transactions:
        value = transaction.transaction_shares * transaction.transaction_price_per_share
        if value >= min_transaction_value:
            return True
    return False


def is_direct_ownership(filing_data: FilingData) -> bool:
    return filing_data.primary_document.owner_relationship == 'D'


def contains_non_derivative_transaction(filing_data: FilingData) -> bool:
    return filing_data.primary_document.non_derivative_transactions is not None


def should_store_filing(filing_data: FilingData) -> bool:
    filters = [
        filter_form_type,
        filter_transaction_codes,
        contains_non_derivative_transaction,
        filter_significant_transactions,
        is_direct_ownership,
    ]

    for filter in filters:
        if not filter(filing_data):
            return False
    return True 