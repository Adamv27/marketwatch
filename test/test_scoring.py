from datetime import datetime, timedelta
from backend.models import (
    FilingData, OwnerData, CompanyData, PrimaryDocument, NonDerivativeTransaction,
)
from backend.scoring import determine_direction, calculate_cluster_score, calculate_cluster_velocity, score_filing


def make_transaction(code: str = "P", shares: float = 1000, price: float = 50.0, transaction_date: str | None = None) -> NonDerivativeTransaction:
    if transaction_date is None:
        transaction_date = datetime.now().strftime('%Y-%m-%d')
    return NonDerivativeTransaction(
        security_title="Common Stock",
        transaction_date=transaction_date,
        transaction_code=code,
        is_equity_swap=False,
        transaction_shares=shares,
        transaction_price_per_share=price,
        transaction_aquired_disposed_code="A",
        shares_owned_following_transaction=5000,
        ownership_nature="D",
        footnote_ids=[],
    )


def make_filing_dict(
    cik: str = "0000000001",
    name: str = "Test Owner",
    role: str = "director",
    ticker: str = "TEST",
    transactions: list[NonDerivativeTransaction] | None = None,
    accepted_date: datetime | None = None,
) -> dict:
    filing = FilingData(
        owner=OwnerData(company_conformed_name=name, cik=cik, organization_name=""),
        company=CompanyData(company_conformed_name="Test Co", cik="0000000002", organization_name="", standard_industrial_classification=""),
        primary_document=PrimaryDocument(
            owner_relationship=role,
            trading_symbol=ticker,
            non_derivative_transactions=transactions or [make_transaction()],
            derivative_transactions=[],
            footnotes={},
            has_direct_equivalent_control=False,
            data_url="https://example.com/filing",
        ),
        accepted_date=accepted_date or datetime.now(),
    )
    return filing.model_dump()


# determine_direction

def test_direction_purchase():
    f = make_filing_dict(transactions=[make_transaction("P")])
    assert determine_direction(f) == "P"


def test_direction_sale():
    f = make_filing_dict(transactions=[make_transaction("S")])
    assert determine_direction(f) == "S"


def test_direction_majority_wins():
    f = make_filing_dict(transactions=[make_transaction("P"), make_transaction("P"), make_transaction("S")])
    assert determine_direction(f) == "P"


def test_direction_tie_returns_none():
    f = make_filing_dict(transactions=[make_transaction("P"), make_transaction("S")])
    assert determine_direction(f) is None


def test_direction_no_ps_transactions():
    f = make_filing_dict(transactions=[make_transaction("M")])
    assert determine_direction(f) is None


def test_direction_ignores_non_ps_codes():
    f = make_filing_dict(transactions=[make_transaction("P"), make_transaction("M"), make_transaction("M")])
    assert determine_direction(f) == "P"


def test_direction_uses_volume_not_count():
    # 1 large buy outweighs 2 small sells
    f = make_filing_dict(transactions=[
        make_transaction("P", shares=5000, price=50.0),
        make_transaction("S", shares=5, price=50.0),
        make_transaction("S", shares=5, price=50.0),
    ])
    assert determine_direction(f) == "P"


# calculate_cluster_score

def test_single_insider_cluster():
    f = make_filing_dict(role="ceo")
    result = calculate_cluster_score(f, peer_filings=[f])
    assert result['aligned_insiders'] == 1
    # Single insider has no cluster velocity, but score still reflects breadth × quality
    assert result['velocity'] == 0.0
    assert result['score'] == round((1 / 5) * (0.95 / 0.95), 3)  # 0.2


def test_cluster_multiple_distinct_insiders():
    f1 = make_filing_dict(cik="001", name="A", role="ceo")
    f2 = make_filing_dict(cik="002", name="B", role="cfo")
    f3 = make_filing_dict(cik="003", name="C", role="director")

    result = calculate_cluster_score(f1, peer_filings=[f1, f2, f3])
    assert result['aligned_insiders'] == 3
    assert len(result['insiders']) == 3


def test_cluster_deduplicates_by_cik():
    f1 = make_filing_dict(cik="001", name="A", role="ceo")
    f2 = make_filing_dict(cik="001", name="A", role="ceo")

    result = calculate_cluster_score(f1, peer_filings=[f1, f2])
    assert result['aligned_insiders'] == 1


def test_cluster_opposite_direction_weakens_score():
    buyer = make_filing_dict(cik="001", name="Buyer", role="director", transactions=[make_transaction("P")])
    seller = make_filing_dict(cik="002", name="Seller", role="ceo", transactions=[make_transaction("S")])

    result = calculate_cluster_score(buyer, peer_filings=[buyer, seller])
    assert result['aligned_insiders'] == 1
    assert result['opposed_insiders'] == 1
    # net_count = 0, so breadth = 0, score = 0
    assert result['score'] == 0.0


def test_cluster_opposed_insider_drags_score_below_no_opposition():
    buyers_only = [make_filing_dict(cik=f"b{i}", role="director") for i in range(3)]
    buyers_with_seller = buyers_only + [
        make_filing_dict(cik="s1", role="ceo", transactions=[make_transaction("S")])
    ]

    score_clean = calculate_cluster_score(buyers_only[0], peer_filings=buyers_only)['score']
    score_opposed = calculate_cluster_score(buyers_only[0], peer_filings=buyers_with_seller)['score']
    assert score_opposed < score_clean


def test_cluster_small_opposing_volume_barely_affects_score():
    # 3 directors each buy $50k, 1 VP sells $500 — VP's opposition is negligible
    big_buyers = [
        make_filing_dict(cik=f"b{i}", role="director", transactions=[make_transaction("P", shares=1000, price=50.0)])
        for i in range(3)
    ]
    tiny_seller = make_filing_dict(cik="s1", role="vp", transactions=[make_transaction("S", shares=100, price=5.0)])

    score_clean = calculate_cluster_score(big_buyers[0], peer_filings=big_buyers)['score']
    score_with_tiny_sell = calculate_cluster_score(big_buyers[0], peer_filings=big_buyers + [tiny_seller])['score']

    # The tiny sell should barely move the score compared to a same-volume seller
    big_seller = make_filing_dict(cik="s2", role="vp", transactions=[make_transaction("S", shares=1000, price=50.0)])
    score_with_big_sell = calculate_cluster_score(big_buyers[0], peer_filings=big_buyers + [big_seller])['score']

    assert score_with_tiny_sell > score_with_big_sell
    assert score_clean > score_with_tiny_sell


def test_cluster_filing_always_counts_itself():
    # CEO buys 50k shares, but all 3 peers sold — filing's own insider still counts
    ceo_buyer = make_filing_dict(cik="ceo1", role="ceo", transactions=[make_transaction("P", shares=50000, price=10.0)])
    sellers = [
        make_filing_dict(cik=f"s{i}", role="director", transactions=[make_transaction("S", shares=1000, price=10.0)])
        for i in range(3)
    ]

    # Peers don't include the CEO's own filing (e.g., it hasn't been stored yet)
    result = calculate_cluster_score(ceo_buyer, peer_filings=sellers)
    # Filing's insider is included even though it wasn't in peer_filings
    assert result['aligned_insiders'] == 1
    assert result['opposed_insiders'] == 3
    # Score is low because more insiders oppose than agree, but we still get a full breakdown
    assert len(result['insiders']) == 4


def test_cluster_no_direction_returns_zero():
    f = make_filing_dict(transactions=[make_transaction("M")])
    result = calculate_cluster_score(f, peer_filings=[f])
    assert result['score'] == 0.0
    assert result['aligned_insiders'] == 0


def test_cluster_ceo_higher_quality_than_directors():
    ceos = [make_filing_dict(cik=f"c{i}", role="ceo") for i in range(3)]
    dirs = [make_filing_dict(cik=f"d{i}", role="director") for i in range(3)]

    ceo_result = calculate_cluster_score(ceos[0], peer_filings=ceos)
    dir_result = calculate_cluster_score(dirs[0], peer_filings=dirs)

    assert ceo_result['score'] > dir_result['score']
    assert ceo_result['aligned_insiders'] == dir_result['aligned_insiders']


def test_cluster_cap_saturates_breadth():
    filings = [make_filing_dict(cik=f"c{i}", role="ceo") for i in range(6)]
    result = calculate_cluster_score(filings[0], peer_filings=filings)

    # net_count = 6, breadth capped at 1.0 (6 > CLUSTER_CAP of 5)
    # All same role and same volume, so quality = 0.95 / 0.95 = 1.0
    # Score may be slightly below 1.0 due to intra-day velocity decay
    assert result['score'] > 0.9
    assert result['aligned_insiders'] == 6


def test_cluster_volume_weight():
    # Equal roles but different volumes — the one with more volume dominates weighted_sum
    small = make_filing_dict(cik="001", role="ceo", transactions=[make_transaction("P", shares=100, price=10.0)])
    big = make_filing_dict(cik="002", role="ceo", transactions=[make_transaction("P", shares=10000, price=10.0)])

    result = calculate_cluster_score(small, peer_filings=[small, big])
    # big has 100x the volume, so it dominates the weighted_sum
    assert result['insiders'][0]['volume'] == 1000.0
    assert result['insiders'][1]['volume'] == 100000.0


# calculate_cluster_velocity

def test_velocity_single_insider_is_zero():
    now = datetime(2026, 4, 8)
    insiders = [{'transaction_date': now}]
    assert calculate_cluster_velocity(insiders, now) == 0.0


def test_velocity_empty_is_zero():
    now = datetime(2026, 4, 8)
    assert calculate_cluster_velocity([], now) == 0.0


def test_velocity_all_recent_is_high():
    now = datetime(2026, 4, 8)
    insiders = [
        {'transaction_date': now},
        {'transaction_date': now - timedelta(days=1)},
        {'transaction_date': now - timedelta(days=2)},
    ]
    assert calculate_cluster_velocity(insiders, now) > 0.8


def test_velocity_spread_out_is_lower():
    now = datetime(2026, 4, 8)
    recent = [
        {'transaction_date': now},
        {'transaction_date': now - timedelta(days=1)},
        {'transaction_date': now - timedelta(days=2)},
    ]
    spread = [
        {'transaction_date': now},
        {'transaction_date': now - timedelta(days=10)},
        {'transaction_date': now - timedelta(days=25)},
    ]
    assert calculate_cluster_velocity(recent, now) > calculate_cluster_velocity(spread, now)


def test_velocity_old_trades_contribute_little():
    now = datetime(2026, 4, 8)
    insiders = [
        {'transaction_date': now},
        {'transaction_date': now - timedelta(days=29)},
    ]
    # The 29-day-old trade should contribute ~5%, so velocity ≈ 0.525
    velocity = calculate_cluster_velocity(insiders, now)
    assert 0.4 < velocity < 0.7


def test_velocity_boosts_cluster_score():
    now = datetime(2026, 4, 8)
    recent_filings = [
        make_filing_dict(
            cik=f"r{i}", role="director",
            transactions=[make_transaction(transaction_date=(now - timedelta(days=i)).strftime('%Y-%m-%d'))],
        )
        for i in range(3)
    ]
    spread_filings = [
        make_filing_dict(
            cik=f"s{i}", role="director",
            transactions=[make_transaction(transaction_date=(now - timedelta(days=i * 10)).strftime('%Y-%m-%d'))],
        )
        for i in range(3)
    ]

    recent_score = calculate_cluster_score(recent_filings[0], peer_filings=recent_filings)['score']
    spread_score = calculate_cluster_score(spread_filings[0], peer_filings=spread_filings)['score']
    assert recent_score > spread_score


# score_filing

def test_score_filing_wraps_cluster():
    f = make_filing_dict(role="ceo", transactions=[make_transaction("P")])
    result = score_filing(f, peer_filings=[f])
    assert result['direction'] == "P"
    assert 'cluster' in result
    assert result['cluster']['aligned_insiders'] == 1
    assert 'velocity' in result['cluster']
