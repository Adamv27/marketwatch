import xmltodict

from backend.scraping import parse_transaction_table
from backend.models import NonDerivativeTransaction


def load_xml_file(file_path: str) -> str:
    with open(file_path, 'r') as file:
        file_content = file.read()
        return xmltodict.parse(file_content)


def test_parse_two_non_derivatives():
    xml_content = load_xml_file('test/resources/two_non_derivatives.xml')

    table = xml_content['ownershipDocument']['nonDerivativeTable']
    non_derivative_transactions = parse_transaction_table(table, 'nonDerivativeTransaction')
    assert len(non_derivative_transactions) == 2

    for transaction in non_derivative_transactions:
        NonDerivativeTransaction(**transaction)
        

def test_parse_one_non_derivatives():
    xml_content = load_xml_file('test/resources/one_non_derivative.xml')

    table = xml_content['ownershipDocument']['nonDerivativeTable']
    non_derivative_transactions = parse_transaction_table(table, 'nonDerivativeTransaction')
    assert len(non_derivative_transactions) == 1

    transaction_model = NonDerivativeTransaction(**non_derivative_transactions[0])
    assert transaction_model.security_title == 'Common Stock'
    assert transaction_model.transaction_date == '2025-07-16'
    assert transaction_model.transaction_code == 'A'
    assert transaction_model.is_equity_swap == False
    assert transaction_model.transaction_shares == 110000
    assert transaction_model.ownership_nature == 'D'