from models import FilingData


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
    if filing_data.primary_document.has_direct_equivalent_control:
        return True
    return filing_data.primary_document.owner_relationship == 'D'


def contains_non_derivative_transaction(filing_data: FilingData) -> bool:
    return filing_data.primary_document.non_derivative_transactions is not None


def is_not_10b5_1(filing_data: FilingData) -> bool:
    for footnote in filing_data.primary_document.footnotes:
        if '10b5-1' in footnote.lower():
            return False
    return True


def should_store_filing(filing_data: FilingData) -> bool:
    filters = [
        filter_transaction_codes,
        contains_non_derivative_transaction,
        filter_significant_transactions,
        is_direct_ownership,
        is_not_10b5_1,
    ]

    for filter in filters:
        if not filter(filing_data):
            return False
    return True 