import logging

from backend.models import FilingData
from config import config


_log = logging.getLogger(__name__)


def filter_transaction_codes(filing_data: FilingData) -> bool:
    transaction_codes = [transaction.transaction_code for transaction in filing_data.primary_document.non_derivative_transactions]

    any_allowed_transaction_codes = any(
        code in config.ALLOWED_TRANSACTION_CODES
        for code in transaction_codes
    )

    if not any_allowed_transaction_codes:
        _log.info(f'{filing_data.company_name} has transaction codes: {", ".join(transaction_codes)}')
        return False
    return True


def filter_significant_transactions(filing_data: FilingData) -> bool:
    total = sum(
        transaction.transaction_shares * transaction.transaction_price_per_share
        for transaction in filing_data.primary_document.non_derivative_transactions
        if transaction.transaction_code in config.ALLOWED_TRANSACTION_CODES
    )
    if total < config.MIN_TRANSACTION_VALUE:
        _log.info(f'{filing_data.company_name} total transaction value ${total:,.2f} below minimum ${config.MIN_TRANSACTION_VALUE:,}')
        return False
    return True


def is_direct_ownership(filing_data: FilingData) -> bool:
    if filing_data.primary_document.has_direct_equivalent_control:
        return True
    
    for transaction in filing_data.primary_document.non_derivative_transactions:
        if transaction.ownership_nature == 'D':
            return True
    _log.info(f'{filing_data.company_name} has no direct ownership transactions')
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
    footnotes = filing_data.primary_document.footnotes
    for transaction in filing_data.primary_document.non_derivative_transactions:
        if transaction.transaction_code in config.ALLOWED_TRANSACTION_CODES and not transaction_is_10b5_1(transaction, footnotes):
            return True
    _log.info(f'{filing_data.company_name} has no non-10b5-1 P/S transactions')
    return False


def filing_passes_filters(filing_data: FilingData) -> bool:
    filters = [
        contains_non_derivative_transaction,
        filter_transaction_codes,
        filter_significant_transactions,
    ]
    if config.FILTER_DIRECT_OWNERSHIP:
        filters.append(is_direct_ownership)
    if config.FILTER_10B5_1:
        filters.append(is_not_10b5_1)

    for filter in filters:
        if not filter(filing_data):
            return False
    
    return True 