import logging

from backend.models import FilingData


_log = logging.getLogger(__name__)


def filter_transaction_codes(filing_data: FilingData) -> bool:
    allowed_transaction_codes = {'P', 'S'}

    transaction_codes = [transaction.transaction_code for transaction in filing_data.primary_document.non_derivative_transactions]

    any_allowed_transaction_codes = any(
        code in allowed_transaction_codes
        for code in transaction_codes 
    )

    if not any_allowed_transaction_codes:
        _log.info(f'{filing_data.company_name} has transaction codes: {", ".join(transaction_codes)}')
        return False
    return True


def filter_significant_transactions(filing_data: FilingData) -> bool:
    # TODO: Should we calculate value from the sum of all transactions?
    # Why just per transaction?
    min_transaction_value = 100_000

    for transaction in filing_data.primary_document.non_derivative_transactions:
        value = transaction.transaction_shares * transaction.transaction_price_per_share
        if value >= min_transaction_value:
            return True
    return False


def is_direct_ownership(filing_data: FilingData) -> bool:
    if filing_data.primary_document.has_direct_equivalent_control:
        return True
    
    for transaction in filing_data.primary_document.non_derivative_transactions:
        if transaction.ownership_nature == 'D':
            return True
    return False


def contains_non_derivative_transaction(filing_data: FilingData) -> bool:
    if not filing_data.primary_document.non_derivative_transactions:
        _log.info(f'{filing_data.company_name} has no non-derivative transactions.')
        return False
    return True


def transaction_is_10b5_1(transaction, footnotes: dict[str, str]) -> bool:
    for fid in transaction.footnote_ids:
        if fid in footnotes and '10b5-1' in footnotes[fid].lower():
            return True
    return False


def is_not_10b5_1(filing_data: FilingData) -> bool:
    allowed_codes = {'P', 'S'}
    footnotes = filing_data.primary_document.footnotes
    for transaction in filing_data.primary_document.non_derivative_transactions:
        if transaction.transaction_code in allowed_codes and not transaction_is_10b5_1(transaction, footnotes):
            return True
    _log.info(f'{filing_data.company_name} has no non-10b5-1 P/S transactions')
    return False


def filing_passes_filters(filing_data: FilingData) -> bool:
    filters = [
        contains_non_derivative_transaction,
        filter_transaction_codes,
        #filter_significant_transactions,
        is_direct_ownership,
        is_not_10b5_1,
    ]

    for filter in filters:
        if not filter(filing_data):
            return False
    
    return True 