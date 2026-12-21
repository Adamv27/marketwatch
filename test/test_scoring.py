from datetime import datetime, timedelta
from backend.models import (
    FilingData, OwnerData, CompanyData, PrimaryDocument, NonDerivativeTransaction,
)
from backend.scoring import determine_direction, calculate_cluster_score, calculate_cluster_velocity, calculate_conviction_score, calculate_macd, calculate_seasonality, score_filing
from backend.utils.sectors import extract_sic_code, sic_to_sector


def make_transaction(code: str = "P", shares: float = 1000, price: float = 50.0, transaction_date: str | None = None, shares_owned_following: float = 5000) -> NonDerivativeTransaction:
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
        shares_owned_following_transaction=shares_owned_following,
        ownership_nature="D",
        footnote_ids=[],
    )


def make_filing(
    cik: str = "0000000001",
    name: str = "Test Owner",
    role: str = "director",
    ticker: str = "TEST",
    transactions: list[NonDerivativeTransaction] | None = None,
    accepted_date: datetime | None = None,
    sic: str = "",
) -> FilingData:
    return FilingData(
        owner=OwnerData(company_conformed_name=name, cik=cik, organization_name=""),
        company=CompanyData(company_conformed_name="Test Co", cik="0000000002", organization_name="", standard_industrial_classification=sic),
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


# determine_direction

def test_direction_purchase():
    f = make_filing(transactions=[make_transaction("P")])
    assert determine_direction(f) == "P"


def test_direction_sale():
    f = make_filing(transactions=[make_transaction("S")])
    assert determine_direction(f) == "S"


def test_direction_majority_wins():
    f = make_filing(transactions=[make_transaction("P"), make_transaction("P"), make_transaction("S")])
    assert determine_direction(f) == "P"


def test_direction_tie_returns_none():
    f = make_filing(transactions=[make_transaction("P"), make_transaction("S")])
    assert determine_direction(f) is None


def test_direction_no_ps_transactions():
    f = make_filing(transactions=[make_transaction("M")])
    assert determine_direction(f) is None


def test_direction_ignores_non_ps_codes():
    f = make_filing(transactions=[make_transaction("P"), make_transaction("M"), make_transaction("M")])
    assert determine_direction(f) == "P"


def test_direction_uses_volume_not_count():
    # 1 large buy outweighs 2 small sells
    f = make_filing(transactions=[
        make_transaction("P", shares=5000, price=50.0),
        make_transaction("S", shares=5, price=50.0),
        make_transaction("S", shares=5, price=50.0),
    ])
    assert determine_direction(f) == "P"


# calculate_cluster_score

def test_single_insider_cluster():
    f = make_filing(role="ceo")
    result = calculate_cluster_score(f, peer_filings=[f])
    assert result['aligned_insiders'] == 1
    # Single insider gets neutral velocity (1.0), score = breadth × quality
    assert result['velocity'] == 1.0
    assert result['score'] == round((1 / 3) * (0.95 / 0.95), 3)  # 0.333


def test_cluster_multiple_distinct_insiders():
    f1 = make_filing(cik="001", name="A", role="ceo")
    f2 = make_filing(cik="002", name="B", role="cfo")
    f3 = make_filing(cik="003", name="C", role="director")

    result = calculate_cluster_score(f1, peer_filings=[f1, f2, f3])
    assert result['aligned_insiders'] == 3
    assert len(result['insiders']) == 3


def test_cluster_deduplicates_by_cik():
    f1 = make_filing(cik="001", name="A", role="ceo")
    f2 = make_filing(cik="001", name="A", role="ceo")

    result = calculate_cluster_score(f1, peer_filings=[f1, f2])
    assert result['aligned_insiders'] == 1


def test_cluster_opposite_direction_weakens_score():
    buyer = make_filing(cik="001", name="Buyer", role="director", transactions=[make_transaction("P")])
    seller = make_filing(cik="002", name="Seller", role="ceo", transactions=[make_transaction("S")])

    result = calculate_cluster_score(buyer, peer_filings=[buyer, seller])
    assert result['aligned_insiders'] == 1
    assert result['opposed_insiders'] == 1
    # net_count = 0, so breadth = 0, score = 0
    assert result['score'] == 0.0


def test_cluster_opposed_insider_drags_score_below_no_opposition():
    buyers_only = [make_filing(cik=f"b{i}", role="director") for i in range(3)]
    buyers_with_seller = buyers_only + [
        make_filing(cik="s1", role="ceo", transactions=[make_transaction("S")])
    ]

    score_clean = calculate_cluster_score(buyers_only[0], peer_filings=buyers_only)['score']
    score_opposed = calculate_cluster_score(buyers_only[0], peer_filings=buyers_with_seller)['score']
    assert score_opposed < score_clean


def test_cluster_small_opposing_volume_barely_affects_score():
    # 3 directors each buy $50k, 1 VP sells $500 — VP's opposition is negligible
    big_buyers = [
        make_filing(cik=f"b{i}", role="director", transactions=[make_transaction("P", shares=1000, price=50.0)])
        for i in range(3)
    ]
    tiny_seller = make_filing(cik="s1", role="vp", transactions=[make_transaction("S", shares=100, price=5.0)])

    score_clean = calculate_cluster_score(big_buyers[0], peer_filings=big_buyers)['score']
    score_with_tiny_sell = calculate_cluster_score(big_buyers[0], peer_filings=big_buyers + [tiny_seller])['score']

    # The tiny sell should barely move the score compared to a same-volume seller
    big_seller = make_filing(cik="s2", role="vp", transactions=[make_transaction("S", shares=1000, price=50.0)])
    score_with_big_sell = calculate_cluster_score(big_buyers[0], peer_filings=big_buyers + [big_seller])['score']

    assert score_with_tiny_sell > score_with_big_sell
    assert score_clean > score_with_tiny_sell


def test_cluster_filing_always_counts_itself():
    # CEO buys 50k shares, but all 3 peers sold — filing's own insider still counts
    ceo_buyer = make_filing(cik="ceo1", role="ceo", transactions=[make_transaction("P", shares=50000, price=10.0)])
    sellers = [
        make_filing(cik=f"s{i}", role="director", transactions=[make_transaction("S", shares=1000, price=10.0)])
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
    f = make_filing(transactions=[make_transaction("M")])
    result = calculate_cluster_score(f, peer_filings=[f])
    assert result['score'] == 0.0
    assert result['aligned_insiders'] == 0


def test_cluster_ceo_higher_quality_than_directors():
    ceos = [make_filing(cik=f"c{i}", role="ceo") for i in range(3)]
    dirs = [make_filing(cik=f"d{i}", role="director") for i in range(3)]

    ceo_result = calculate_cluster_score(ceos[0], peer_filings=ceos)
    dir_result = calculate_cluster_score(dirs[0], peer_filings=dirs)

    assert ceo_result['score'] > dir_result['score']
    assert ceo_result['aligned_insiders'] == dir_result['aligned_insiders']


def test_cluster_cap_saturates_breadth():
    filings = [make_filing(cik=f"c{i}", role="ceo") for i in range(6)]
    result = calculate_cluster_score(filings[0], peer_filings=filings)

    # net_count = 6, breadth capped at 1.0 (6 > CLUSTER_CAP of 3)
    # All same role and same volume, so quality = 0.95 / 0.95 = 1.0
    # Score may be slightly below 1.0 due to intra-day velocity decay
    assert result['score'] > 0.9
    assert result['aligned_insiders'] == 6


def test_cluster_volume_weight():
    # Equal roles but different volumes — the one with more volume dominates weighted_sum
    small = make_filing(cik="001", role="ceo", transactions=[make_transaction("P", shares=100, price=10.0)])
    big = make_filing(cik="002", role="ceo", transactions=[make_transaction("P", shares=10000, price=10.0)])

    result = calculate_cluster_score(small, peer_filings=[small, big])
    # big has 100x the volume, so it dominates the weighted_sum
    assert result['insiders'][0]['volume'] == 1000.0
    assert result['insiders'][1]['volume'] == 100000.0


# calculate_cluster_velocity

def test_velocity_single_insider_is_neutral():
    now = datetime(2026, 4, 8)
    insiders = [{'transaction_date': now}]
    assert calculate_cluster_velocity(insiders, now) == 1.0


def test_velocity_empty_is_neutral():
    now = datetime(2026, 4, 8)
    assert calculate_cluster_velocity([], now) == 1.0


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
        make_filing(
            cik=f"r{i}", role="director",
            transactions=[make_transaction(transaction_date=(now - timedelta(days=i)).strftime('%Y-%m-%d'))],
        )
        for i in range(3)
    ]
    spread_filings = [
        make_filing(
            cik=f"s{i}", role="director",
            transactions=[make_transaction(transaction_date=(now - timedelta(days=i * 10)).strftime('%Y-%m-%d'))],
        )
        for i in range(3)
    ]

    recent_score = calculate_cluster_score(recent_filings[0], peer_filings=recent_filings, now=now)['score']
    spread_score = calculate_cluster_score(spread_filings[0], peer_filings=spread_filings, now=now)['score']
    assert recent_score > spread_score


# score_filing

def test_score_filing_wraps_cluster():
    f = make_filing(role="ceo", transactions=[make_transaction("P")])
    result = score_filing(f, peer_filings=[f])
    assert result['direction'] == "P"
    assert 'cluster' in result
    assert result['cluster']['aligned_insiders'] == 1
    assert 'velocity' in result['cluster']


# calculate_conviction_score

def test_conviction_basic_purchase():
    # 2000 shares at $100, 5000 after → prior = 3000, ratio = 200k/300k = 0.667
    # director ownership_score = 0.40, effective_ratio = 0.667 * 1.40 = 0.933
    # volume = $200k → dampener = 1.0
    f = make_filing(transactions=[make_transaction("P", shares=2000, price=100.0, shares_owned_following=5000)])
    result = calculate_conviction_score(f)
    assert result['shares_before'] == 3000.0
    assert result['dollar_volume'] == 200_000.0
    assert result['prior_position_value'] == 300_000.0
    assert result['ratio'] == 0.6667
    assert result['ownership_score'] == 0.40
    assert 0.9 < result['score'] < 1.0


def test_conviction_basic_sale():
    # Sell 2000 shares at $100, 4000 remaining → prior = 6000, ratio = 200k/600k = 0.333
    # director ownership_score = 0.40, effective_ratio = 0.333 * 1.40 = 0.467
    # volume = $200k → dampener = 1.0
    f = make_filing(transactions=[make_transaction("S", shares=2000, price=100.0, shares_owned_following=4000)])
    result = calculate_conviction_score(f)
    assert result['shares_before'] == 6000.0
    assert result['dollar_volume'] == 200_000.0
    assert result['prior_position_value'] == 600_000.0
    assert result['ratio'] == 0.3333
    assert 0.7 < result['score'] < 0.9


def test_conviction_first_time_buyer():
    # Buy 2000 shares at $100 ($200k >= MIN_TRANSACTION_VALUE), own 2000 after → prior = 0 → max conviction
    # volume = $200k → dampener = 1.0
    f = make_filing(transactions=[make_transaction("P", shares=2000, price=100.0, shares_owned_following=2000)])
    result = calculate_conviction_score(f)
    assert result['shares_before'] == 0.0
    assert result['score'] == 1.0


def test_conviction_first_time_buyer_below_threshold():
    # Buy 10 shares at $1 ($10 < MIN_TRANSACTION_VALUE) → new position but too small to be meaningful
    f = make_filing(transactions=[make_transaction("P", shares=10, price=1.0, shares_owned_following=10)])
    result = calculate_conviction_score(f)
    assert result['shares_before'] == 0.0
    assert result['score'] == 0.0


def test_conviction_complete_liquidation():
    # Sell 5000 shares, own 0 after → prior = 5000, ratio = 1.0
    f = make_filing(transactions=[make_transaction("S", shares=5000, price=50.0, shares_owned_following=0)])
    result = calculate_conviction_score(f)
    assert result['shares_before'] == 5000.0
    assert result['ratio'] == 1.0
    assert result['score'] > 0.9


def test_conviction_small_liquidation_dampened():
    # Sell 2887 shares at $17.22 (~$49.7K volume), own 0 after → full liquidation but small dollar amount
    # Without dampener this would score >0.9; dampener scales by ~49700/100000 ≈ 0.497
    f = make_filing(transactions=[make_transaction("S", shares=2887, price=17.22, shares_owned_following=0)])
    result = calculate_conviction_score(f)
    assert result['ratio'] == 1.0
    assert result['score'] < 0.6


def test_conviction_no_direction():
    f = make_filing(transactions=[make_transaction("M")])
    result = calculate_conviction_score(f)
    assert result['score'] == 0.0


def test_conviction_zero_price():
    f = make_filing(transactions=[make_transaction("P", shares=1000, price=0.0)])
    result = calculate_conviction_score(f)
    assert result['score'] == 0.0


def test_conviction_multiple_transactions():
    # Two buys at different prices: 500@$40 then 500@$60 → VWAP = $50k/$1000 = $50
    # shares_owned_following on last txn = 6000 → prior = 6000 - 1000 = 5000
    txns = [
        make_transaction("P", shares=500, price=40.0, shares_owned_following=5500),
        make_transaction("P", shares=500, price=60.0, shares_owned_following=6000),
    ]
    f = make_filing(transactions=txns)
    result = calculate_conviction_score(f)
    assert result['vwap'] == 50.0
    assert result['shares_after'] == 6000.0
    assert result['shares_before'] == 5000.0
    assert result['dollar_volume'] == 50_000.0


def test_conviction_large_position_low_score():
    # Tiny trade: 100 shares at $10 on a 100,000-share position
    f = make_filing(transactions=[make_transaction("P", shares=100, price=10.0, shares_owned_following=100_000)])
    result = calculate_conviction_score(f)
    # ratio = 1000 / (99900 * 10) = 0.001 → very low score
    assert result['score'] < 0.01


def test_conviction_returns_supporting_data():
    f = make_filing(transactions=[make_transaction("P")])
    result = calculate_conviction_score(f)
    expected_keys = {'score', 'dollar_volume', 'prior_position_value', 'ratio', 'ownership_score', 'shares_before', 'shares_after', 'vwap'}
    assert set(result.keys()) == expected_keys


def test_conviction_out_of_order_transactions():
    # Transactions listed out of chronological order — should still use the latest date's shares_owned
    txns = [
        make_transaction("P", shares=500, price=50.0, transaction_date="2026-04-06", shares_owned_following=5500),
        make_transaction("P", shares=500, price=50.0, transaction_date="2026-04-03", shares_owned_following=5000),
    ]
    f = make_filing(transactions=txns)
    result = calculate_conviction_score(f)
    # Sorted by date, last is 2026-04-06 with 5500 shares after
    assert result['shares_after'] == 5500.0
    assert result['shares_before'] == 4500.0


def test_conviction_ceo_scores_higher_than_director():
    txn = [make_transaction("P", shares=1000, price=50.0, shares_owned_following=5000)]
    ceo = make_filing(role="ceo", transactions=txn)
    director = make_filing(role="director", transactions=txn)
    assert calculate_conviction_score(ceo)['score'] > calculate_conviction_score(director)['score']


def test_score_filing_includes_conviction():
    f = make_filing(role="ceo", transactions=[make_transaction("P")])
    result = score_filing(f, peer_filings=[f])
    assert 'conviction' in result
    assert result['conviction']['score'] > 0


# calculate_macd

def _patch_closes(monkeypatch, closes):
    monkeypatch.setattr('backend.scoring.get_past_closes', lambda ticker, date, lookback=30: closes)


def test_macd_insufficient_data_returns_none(monkeypatch):
    _patch_closes(monkeypatch, [100.0] * 20)
    f = make_filing(transactions=[make_transaction("P")])
    assert calculate_macd(f) is None


def test_macd_no_transaction_date_returns_none(monkeypatch):
    _patch_closes(monkeypatch, [100.0] * 80)
    # Transaction code 'M' has no role in earliest_transaction_date filter (only P/S)
    f = make_filing(transactions=[make_transaction("M")])
    assert calculate_macd(f) is None


def test_macd_flat_prices_zero_lines(monkeypatch):
    # On a perfectly flat series, both EMAs converge to the same value → MACD ~ 0
    _patch_closes(monkeypatch, [50.0] * 80)
    f = make_filing(transactions=[make_transaction("P")])
    result = calculate_macd(f)
    assert result is not None
    assert abs(result['macd_line']) < 1e-6
    assert abs(result['signal_line']) < 1e-6
    assert abs(result['histogram']) < 1e-6


def test_macd_uptrend_positive_macd_line(monkeypatch):
    # In any sustained uptrend, the fast EMA leads the slow EMA → MACD line > 0
    closes = [float(i) for i in range(1, 81)]
    _patch_closes(monkeypatch, closes)
    f = make_filing(transactions=[make_transaction("P")])
    result = calculate_macd(f)
    assert result is not None
    assert result['macd_line'] > 0


def test_macd_downtrend_negative_macd_line(monkeypatch):
    closes = [float(i) for i in range(80, 0, -1)]
    _patch_closes(monkeypatch, closes)
    f = make_filing(transactions=[make_transaction("P")])
    result = calculate_macd(f)
    assert result is not None
    assert result['macd_line'] < 0


def test_macd_accelerating_uptrend_is_bullish(monkeypatch):
    # Recently accelerating uptrend → fast EMA pulls above slow EMA above signal line
    closes = [50.0] * 40 + [50.0 + i * 2 for i in range(1, 41)]
    _patch_closes(monkeypatch, closes)
    f = make_filing(transactions=[make_transaction("P")])
    result = calculate_macd(f)
    assert result is not None
    assert result['histogram'] > 0
    assert result['signal'] in ('Bullish', 'Bullish Crossover')


def test_macd_accelerating_downtrend_is_bearish(monkeypatch):
    closes = [50.0] * 40 + [50.0 - i * 2 for i in range(1, 41)]
    _patch_closes(monkeypatch, closes)
    f = make_filing(transactions=[make_transaction("P")])
    result = calculate_macd(f)
    assert result is not None
    assert result['histogram'] < 0
    assert result['signal'] in ('Bearish', 'Bearish Crossover')


def test_macd_returns_expected_keys(monkeypatch):
    closes = [float(i) for i in range(1, 81)]
    _patch_closes(monkeypatch, closes)
    f = make_filing(transactions=[make_transaction("P")])
    result = calculate_macd(f)
    assert set(result.keys()) == {'macd_line', 'signal_line', 'histogram', 'signal', 'momentum', 'series'}
    assert len(result['series']) > 0
    assert set(result['series'][0].keys()) == {'macd', 'signal', 'histogram'}
    # Last point in the series matches the summary values
    assert result['series'][-1]['macd'] == result['macd_line']
    assert result['series'][-1]['signal'] == result['signal_line']


def test_macd_reversal_to_bullish(monkeypatch):
    # Long downtrend then sharp reversal — by the end MACD should be above signal
    closes = [float(80 - i) for i in range(60)] + [float(20 + i * 5) for i in range(20)]
    _patch_closes(monkeypatch, closes)
    f = make_filing(transactions=[make_transaction("P")])
    result = calculate_macd(f)
    assert result is not None
    assert result['histogram'] > 0
    assert result['momentum'] in ('accelerating', 'fading')


# sic_to_sector / extract_sic_code

def test_extract_sic_code_bracketed():
    assert extract_sic_code('ELECTRIC SERVICES [4911]') == 4911


def test_extract_sic_code_bare_numeric():
    assert extract_sic_code('3674') == 3674


def test_extract_sic_code_empty():
    assert extract_sic_code('') is None
    assert extract_sic_code('NO CODE HERE') is None


def test_sic_to_sector_semiconductors():
    assert sic_to_sector('SEMICONDUCTORS [3674]') == 'semiconductors'


def test_sic_to_sector_gold_overrides_metal_mining():
    # SIC 1040 is gold mining specifically; the broader 1000-1099 range maps to materials
    assert sic_to_sector('GOLD MINING [1040]') == 'gold_miners'
    assert sic_to_sector('COPPER ORES [1021]') == 'materials'


def test_sic_to_sector_reit_overrides_holding():
    assert sic_to_sector('REAL ESTATE INVESTMENT TRUSTS [6798]') == 'real_estate'
    assert sic_to_sector('HOLDING COMPANIES [6770]') == 'financials'


def test_sic_to_sector_food_retail_vs_general_retail():
    assert sic_to_sector('GROCERY STORES [5411]') == 'consumer_staples'
    assert sic_to_sector('RETAIL APPAREL [5651]') == 'consumer_discretionary'


def test_sic_to_sector_unknown_falls_back():
    assert sic_to_sector('') == 'unknown'
    assert sic_to_sector('NONSENSE [9999]') == 'unknown'


# calculate_seasonality

def test_seasonality_returns_expected_keys():
    txn = make_transaction("P", transaction_date='2026-11-15')
    f = make_filing(sic='RETAIL [5651]', transactions=[txn])
    result = calculate_seasonality(f)
    expected = {'sector', 'sector_label', 'month', 'bias_value', 'bias_label', 'strength', 'alignment', 'note'}
    assert set(result.keys()) == expected


def test_seasonality_retail_november_is_tailwind():
    txn = make_transaction("P", transaction_date='2026-11-15')
    f = make_filing(sic='RETAIL APPAREL [5651]', transactions=[txn])
    result = calculate_seasonality(f)
    assert result['sector'] == 'consumer_discretionary'
    assert result['bias_value'] == 2
    assert result['alignment'] == 'with'  # buying into a tailwind


def test_seasonality_semis_july_is_headwind():
    txn = make_transaction("P", transaction_date='2026-07-15')
    f = make_filing(sic='SEMICONDUCTORS [3674]', transactions=[txn])
    result = calculate_seasonality(f)
    assert result['sector'] == 'semiconductors'
    assert result['bias_value'] == -2
    assert result['alignment'] == 'against'  # buying against a headwind


def test_seasonality_alignment_sell_with_headwind():
    # Sell into a headwind = trading "with" seasonality
    txn = make_transaction("S", transaction_date='2026-07-15')
    f = make_filing(sic='SEMICONDUCTORS [3674]', transactions=[txn])
    result = calculate_seasonality(f)
    assert result['alignment'] == 'with'


def test_seasonality_neutral_month_no_alignment():
    # Staples in January = bias 0 → alignment n/a regardless of direction
    txn = make_transaction("P", transaction_date='2026-01-15')
    f = make_filing(sic='FOOD AND KINDRED PRODUCTS [2000]', transactions=[txn])
    result = calculate_seasonality(f)
    assert result['bias_value'] == 0
    assert result['alignment'] == 'n/a'


def test_seasonality_no_direction_no_alignment():
    txn = make_transaction("M", transaction_date='2026-11-15')
    f = make_filing(sic='RETAIL APPAREL [5651]', transactions=[txn])
    result = calculate_seasonality(f)
    # November retail has bias +2 but no P/S → alignment can't be computed
    assert result['alignment'] == 'n/a'


def test_seasonality_unknown_sector_is_neutral():
    txn = make_transaction("P", transaction_date='2026-04-15')
    f = make_filing(sic='', transactions=[txn])
    result = calculate_seasonality(f)
    assert result['sector'] == 'unknown'
    assert result['bias_value'] == 0
    assert result['alignment'] == 'n/a'


def test_seasonality_falls_back_to_accepted_date():
    # No P/S transactions → earliest_transaction_date is None, falls back to accepted_date
    txn = make_transaction("M", transaction_date='2026-07-15')
    accepted = datetime(2026, 11, 1)
    f = make_filing(sic='RETAIL APPAREL [5651]', transactions=[txn], accepted_date=accepted)
    result = calculate_seasonality(f)
    assert result['month'] == 11  # taken from accepted_date, not the M transaction


def test_score_filing_includes_seasonality():
    f = make_filing(sic='SEMICONDUCTORS [3674]', transactions=[make_transaction("P")])
    result = score_filing(f, peer_filings=[f])
    assert 'seasonality' in result
    assert result['seasonality']['sector'] == 'semiconductors'
