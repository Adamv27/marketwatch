from datetime import datetime
from backend.models import (
    FilingData, OwnerData, CompanyData, PrimaryDocument, NonDerivativeTransaction,
)
from backend.filtering import (
    contains_non_derivative_transaction,
    filter_transaction_codes,
    is_direct_ownership,
    is_not_10b5_1,
)


def make_filing(
    transactions: list[NonDerivativeTransaction] | None = None,
    footnotes: dict[str, str] | None = None,
    has_direct_equivalent_control: bool = False,
) -> FilingData:
    return FilingData(
        owner=OwnerData(company_conformed_name="Test Owner", cik="0000000001", organization_name=""),
        company=CompanyData(company_conformed_name="Test Co", cik="0000000002", organization_name="", standard_industrial_classification=""),
        primary_document=PrimaryDocument(
            owner_relationship="Director",
            trading_symbol="TEST",
            non_derivative_transactions=transactions or [],
            derivative_transactions=[],
            footnotes=footnotes or {},
            has_direct_equivalent_control=has_direct_equivalent_control,
            data_url="https://example.com/filing",
        ),
        accepted_date=datetime(2026, 4, 1),
    )


def make_transaction(code: str = "P", ownership_nature: str = "D", footnote_ids: list[str] | None = None) -> NonDerivativeTransaction:
    return NonDerivativeTransaction(
        security_title="Common Stock",
        transaction_date="2026-04-01",
        transaction_code=code,
        is_equity_swap=False,
        transaction_shares=1000,
        transaction_price_per_share=50.0,
        transaction_aquired_disposed_code="A",
        shares_owned_following_transaction=5000,
        ownership_nature=ownership_nature,
        footnote_ids=footnote_ids or [],
    )


# contains_non_derivative_transaction

def test_no_transactions_fails():
    filing = make_filing([])
    assert contains_non_derivative_transaction(filing) is False


def test_with_transactions_passes():
    filing = make_filing([make_transaction()])
    assert contains_non_derivative_transaction(filing) is True


# filter_transaction_codes

def test_purchase_passes():
    filing = make_filing([make_transaction("P")])
    assert filter_transaction_codes(filing) is True


def test_sale_passes():
    filing = make_filing([make_transaction("S")])
    assert filter_transaction_codes(filing) is True


def test_grant_fails():
    filing = make_filing([make_transaction("A")])
    assert filter_transaction_codes(filing) is False


def test_conversion_fails():
    filing = make_filing([make_transaction("C")])
    assert filter_transaction_codes(filing) is False


def test_gift_fails():
    filing = make_filing([make_transaction("G")])
    assert filter_transaction_codes(filing) is False


def test_other_fails():
    filing = make_filing([make_transaction("J")])
    assert filter_transaction_codes(filing) is False


def test_mixed_codes_passes_if_any_allowed():
    filing = make_filing([make_transaction("J"), make_transaction("P")])
    assert filter_transaction_codes(filing) is True


def test_multiple_disallowed_codes_fails():
    filing = make_filing([make_transaction("C"), make_transaction("A"), make_transaction("J")])
    assert filter_transaction_codes(filing) is False


# is_direct_ownership

def test_direct_transaction_passes():
    filing = make_filing([make_transaction(ownership_nature="D")])
    assert is_direct_ownership(filing) is True


def test_indirect_transaction_fails():
    filing = make_filing([make_transaction(ownership_nature="I")])
    assert is_direct_ownership(filing) is False


def test_mixed_ownership_passes_if_any_direct():
    filing = make_filing([make_transaction(ownership_nature="I"), make_transaction(ownership_nature="D")])
    assert is_direct_ownership(filing) is True


def test_direct_equivalent_control_passes():
    filing = make_filing(
        [make_transaction(ownership_nature="I")],
        has_direct_equivalent_control=True,
    )
    assert is_direct_ownership(filing) is True


def test_no_transactions_and_no_control_fails():
    filing = make_filing([])
    assert is_direct_ownership(filing) is False


# is_not_10b5_1

def test_no_footnotes_passes_10b5_1():
    filing = make_filing([make_transaction()])
    assert is_not_10b5_1(filing) is True


def test_transaction_with_10b5_1_footnote_fails():
    footnotes = {"F1": "The sales were effected pursuant to a Rule 10b5-1 plan."}
    filing = make_filing([make_transaction("S", footnote_ids=["F1"])], footnotes=footnotes)
    assert is_not_10b5_1(filing) is False


def test_transaction_with_non_10b5_1_footnote_passes():
    footnotes = {"F1": "Shares held in a family trust."}
    filing = make_filing([make_transaction("P", footnote_ids=["F1"])], footnotes=footnotes)
    assert is_not_10b5_1(filing) is True


def test_10b5_1_on_one_transaction_passes_if_other_is_not():
    footnotes = {"F1": "Pursuant to a Rule 10b5-1 plan.", "F2": "Direct ownership."}
    txns = [
        make_transaction("P", footnote_ids=["F2"]),
        make_transaction("S", footnote_ids=["F1"]),
    ]
    filing = make_filing(txns, footnotes=footnotes)
    assert is_not_10b5_1(filing) is True


def test_all_ps_transactions_10b5_1_fails():
    footnotes = {"F1": "Pursuant to a Rule 10b5-1 plan."}
    txns = [
        make_transaction("P", footnote_ids=["F1"]),
        make_transaction("S", footnote_ids=["F1"]),
    ]
    filing = make_filing(txns, footnotes=footnotes)
    assert is_not_10b5_1(filing) is False


def test_transaction_without_footnote_ids_passes():
    footnotes = {"F1": "Pursuant to a Rule 10b5-1 plan."}
    filing = make_filing([make_transaction("P")], footnotes=footnotes)
    assert is_not_10b5_1(filing) is True
