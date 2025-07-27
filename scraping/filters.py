allowed_form_types = {'4'}

allowed_transaction_codes = {'P', 'S'} # maybe more like X etc

min_transaction_value = 100_000 # can modify for less or more

def filter_form_type(form_type: str) -> bool:
    return form_type in allowed_form_types

def filter_transaction_codes(tx_code: str) -> bool:
    return tx_code in allowed_transaction_codes

def filter_significant_transactions(shares: float, price: float) -> bool:
    value = float(shares) * float(price)
    return value >= min_transaction_value
