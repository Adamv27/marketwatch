from models import FilingData

allowed_form_types = {'4'}

def filter_form_type(filing_data: FilingData) -> bool:
    allowed_form_types = {'4'}
    return filing_data.form_type in allowed_form_types


def filter_transaction_codes(filing_data: FilingData) -> bool:
    allowed_transaction_codes = {'P', 'S'}

    for transaction in filing_data.primary_document.non_derivative_transactions:
        if transaction.transaction_code in allowed_transaction_codes:
            return True
    
    for transaction in filing_data.primary_document.derivative_transactions:
        if transaction.transaction_code in allowed_transaction_codes:
            return True

    return False


def filter_significant_transactions(filing_data: FilingData) -> bool:
    min_transaction_value = 100_000

    for transaction in filing_data.primary_document.non_derivative_transactions:
        value = float(transaction.transaction_shares) * float(transaction.transaction_price_per_share)
        if value >= min_transaction_value:
            return True
    return False


def should_store_filing(filing_data: FilingData) -> bool:
    filters = [
        filter_form_type,
        filter_transaction_codes,
        filter_significant_transactions,
    ]

    for filter in filters:
        if not filter(filing_data):
            return False
    return True 