import logging
import math
import requests
import finnhub;
import os;
import time
from collections import Counter
from datetime import datetime, timedelta

from backend.utils.mongo import get_filings_by_ticker
from config import config


_log = logging.getLogger(__name__)


finnhub_API_Key = os.getenv('matt_API_Key')
finnhub_client_MVD = finnhub.Client(api_key=finnhub_API_Key)
alpha_vantage_key = os.getenv('aplha_vantage_key')

def get_past_closes(ticker: str, filing_date: datetime, lookback: int = 30) -> list[float]:
        url = 'https://www.alphavantage.co/query'
        params = {
            'function': 'TIME_SERIES_DAILY',
            'symbol': ticker,
            'outputsize': 'compact',
            'apikey': alpha_vantage_key
        }

        response = requests.get(url, params=params, timeout=10)
        data = response.json()

        time_series = data.get('Time Series (Daily)')

        price_data = [
            (datetime.strptime(date_str, "%Y-%m-%d"), float(day_data['4. close']))
            for date_str, day_data in time_series.items()
        ]
        price_data = price_data[::-1]

        filing_index = None
        for i, (date, _) in enumerate(price_data):
            if date.date() <= filing_date.date():
                filing_index = i

        slice_end = filing_index + lookback
        selected = price_data[filing_index:slice_end]
        return [close for _, close in selected]

def calculate_dip_score(ticker: str, filing_date: datetime) -> float:
    prior_closes = get_past_closes(ticker, filing_date, lookback=31)

    if not prior_closes:
        print('empty prior closes')
        return 0.0
    
    filing_price = prior_closes[0]
    prior_30 = prior_closes[1:31]
    high_30 = max(prior_30)
    dip_score = (high_30 - filing_price) / high_30
    dip_score = max(0.0, min(1.0, dip_score))
    return round(dip_score, 3)


def calculate_ownership_score(title:str) -> float:
    return config.OWNERSHIP_SCORES.get(title, config.OWNERSHIP_SCORES.get('other', 0.0))

def calculate_rsi(ticker: str, filing_date: datetime, period: int = 14) -> float:
    #track price changes over past 14 days
    #cacluclate daily price change\

    past_14 = get_past_closes(ticker, filing_date, lookback=period + 1)

    #RSI calculated using wilder smoothing, 
    # find first average gain = mean of first N gains
    #first average loss = mean of first N losses
    #then for each subsuqeuent day
    #avg_gain = (prev_avg_gain * (N - 1) + current_gain) /  N
    #avg_loss = (prev_avg_loss * (N - 1) + current_loss) /  N
    #RS = avg_gain / avg_loss
    #RSI = 100 - (100 / (1 + RS))

    #price changes of today minus yeterda
    deltas = [past_14[i] - past_14[i - 1] for i in range(1, len(past_14))]
    #gain would be the + delta
    gains_array = [delta if delta > 0 else 0.0 for delta in deltas]
    #losses are negative delta
    losses_array = [abs(delta) if delta < 0 else 0.0 for delta in deltas]

    #first average gain/loss
    avg_gain = sum(gains_array[:period]) / period
    avg_loss = sum(losses_array[:period]) / period
    
    #then do the wilder formula, the avg_gain or avg_loss from above
    for i in range(period, len(gains_array)):
        gain = gains_array[i]
        loss = losses_array[i]
        avg_gain = (avg_gain * (period - 1) + gain) / period
        avg_loss = (avg_loss * (period - 1) + loss) / period

    if avg_loss == 0:
        print('Cannot divide by zero')
        rs = float('inf')
        rsi = 100.0
    else:
        rs = avg_gain / avg_loss
        rsi = 100 - (100 / (1 + rs))

    #If the 15 most recent closes are such that the average gain over 14 days is small and average loss is large,
    # RSI might be <30 (oversold). Conversely, strong recent gains push RSI toward >70 (overbought).
    return round(rsi, 2)


def max_ownership_score():
    return max(config.OWNERSHIP_SCORES.values()) if config.OWNERSHIP_SCORES else 1.0


def transaction_volume(filing: dict) -> float:
    return sum(
        t['transaction_shares'] * t['transaction_price_per_share']
        for t in filing['primary_document']['non_derivative_transactions']
        if t['transaction_code'] in ('P', 'S')
    )


def determine_direction(filing: dict) -> str | None:
    volume = {'P': 0.0, 'S': 0.0}
    for t in filing['primary_document']['non_derivative_transactions']:
        code = t['transaction_code']
        if code in volume:
            volume[code] += t['transaction_shares'] * t['transaction_price_per_share']
    if volume['P'] == 0.0 and volume['S'] == 0.0:
        return None
    if volume['P'] == volume['S']:
        return None
    return 'P' if volume['P'] > volume['S'] else 'S'


def calculate_conviction_score(filing: dict) -> dict:
    zero = {
        'score': 0.0,
        'dollar_volume': 0.0,
        'prior_position_value': 0.0,
        'ratio': 0.0,
        'shares_before': 0.0,
        'shares_after': 0.0,
        'vwap': 0.0,
    }

    direction = determine_direction(filing)
    if direction is None:
        return zero

    txns = sorted(
        (t for t in filing['primary_document']['non_derivative_transactions']
         if t['transaction_code'] in ('P', 'S')),
        key=lambda t: t['transaction_date'],
    )
    if not txns:
        return zero

    # Dominant-direction transactions for dollar volume and VWAP
    dir_txns = [t for t in txns if t['transaction_code'] == direction]
    dollar_volume = sum(t['transaction_shares'] * t['transaction_price_per_share'] for t in dir_txns)
    dir_shares = sum(t['transaction_shares'] for t in dir_txns)

    if dir_shares == 0 or dollar_volume == 0:
        return zero

    # Volume Weighted Average Price - the average price paid per share across all transactions in the filing, weighted by how many shares were traded at each price
    vwap = dollar_volume / dir_shares

    # Chronologically last P/S transaction has the final shares_owned_following_transaction
    shares_after = txns[-1]['shares_owned_following_transaction']

    # Net share change across ALL P/S transactions in the filing
    purchased = sum(t['transaction_shares'] for t in txns if t['transaction_code'] == 'P')
    sold = sum(t['transaction_shares'] for t in txns if t['transaction_code'] == 'S')
    net_change = purchased - sold
    shares_before = max(shares_after - net_change, 0.0)

    prior_position_value = shares_before * vwap

    role = filing['primary_document']['owner_relationship']
    ownership_score = calculate_ownership_score(role)

    if prior_position_value <= 0:
        ratio = float('inf')
        score = 1.0 if dollar_volume >= config.MIN_TRANSACTION_VALUE else 0.0
    else:
        ratio = dollar_volume / prior_position_value
        effective_ratio = ratio * (1 + ownership_score)
        score = round(1 - math.exp(-config.CONVICTION_DECAY * effective_ratio), 3)

    volume_dampener = min(dollar_volume / config.CONVICTION_VOLUME_BASELINE, 1.0)
    score = round(score * volume_dampener, 3)

    return {
        'score': score,
        'dollar_volume': round(dollar_volume, 2),
        'prior_position_value': round(prior_position_value, 2),
        'ratio': round(ratio, 4) if ratio != float('inf') else None,
        'ownership_score': ownership_score,
        'shares_before': round(shares_before, 2),
        'shares_after': round(shares_after, 2),
        'vwap': round(vwap, 4),
    }


def _earliest_transaction_date(filing: dict) -> datetime | None:
    dates = []
    for t in filing['primary_document']['non_derivative_transactions']:
        if t['transaction_code'] in ('P', 'S') and t.get('transaction_date'):
            try:
                dates.append(datetime.strptime(t['transaction_date'], '%Y-%m-%d'))
            except ValueError:
                continue
    return min(dates) if dates else None


# exp(-3) ≈ 0.05, meaning a trade at the edge of the TTL window
# contributes only 5% as much as a trade filed today
DECAY_BOUNDARY_WEIGHT = 3.0


def calculate_cluster_velocity(aligned_insiders: list[dict], now: datetime) -> float:
    """How recently are aligned trades bunched together?

    Uses exponential decay over the TTL window so trades in the last few days
    count far more than trades from weeks ago.  Returns 0-1 where 1 means every
    aligned trade landed right now and values near 0 mean they are spread across
    the full window.  A single insider returns 1.0 (neutral).
    """
    if not aligned_insiders or len(aligned_insiders) <= 1:
        return 1.0

    decay = DECAY_BOUNDARY_WEIGHT / config.SCORING_WINDOW

    total = 0.0
    for insider in aligned_insiders:
        trade_date = insider.get('transaction_date')
        if trade_date is None:
            continue
        if isinstance(trade_date, str):
            trade_date = datetime.fromisoformat(trade_date)
        days_ago = max((now - trade_date).total_seconds() / 86400, 0.0)
        total += math.exp(-decay * days_ago)

    # Normalize: 1.0 when all trades happen today, lower when spread out
    max_total = len(aligned_insiders)  # all traded today → exp(0) = 1 each
    return round(total / max_total, 3)


def calculate_cluster_score(filing: dict, peer_filings: list[dict] | None = None) -> dict:
    ticker = filing['primary_document']['trading_symbol']
    direction = determine_direction(filing)

    if direction is None:
        return {
            'score': 0.0,
            'aligned_insiders': 0,
            'opposed_insiders': 0,
            'weighted_sum': 0.0,
            'insiders': [],
        }

    if peer_filings is None:
        peer_filings = get_filings_by_ticker(ticker, days=config.SCORING_WINDOW)

    # Always include the current filing's insider first
    own_cik = filing['owner']['cik']
    own_role = filing['primary_document']['owner_relationship']
    own_volume = transaction_volume(filing)
    seen_ciks = {
        own_cik: {
            'cik': own_cik,
            'name': filing['owner']['company_conformed_name'],
            'role': own_role,
            'direction': direction,
            'ownership_score': calculate_ownership_score(own_role),
            'volume': round(own_volume, 2),
            'transaction_date': _earliest_transaction_date(filing),
        }
    }

    for peer in peer_filings:
        peer_direction = determine_direction(peer)
        if peer_direction is None:
            continue
        cik = peer['owner']['cik']
        if cik in seen_ciks:
            continue
        role = peer['primary_document']['owner_relationship']
        volume = transaction_volume(peer)
        seen_ciks[cik] = {
            'cik': cik,
            'name': peer['owner']['company_conformed_name'],
            'role': role,
            'direction': peer_direction,
            'ownership_score': calculate_ownership_score(role),
            'volume': round(volume, 2),
            'transaction_date': _earliest_transaction_date(peer),
        }

    insiders = list(seen_ciks.values())
    aligned = [i for i in insiders if i['direction'] == direction]
    opposed = [i for i in insiders if i['direction'] != direction]

    # Volume-weighted ownership: each insider's role score scaled by their dollar volume
    total_volume = sum(i['volume'] for i in insiders)
    if total_volume == 0:
        weighted_sum = 0.0
    else:
        weighted_sum = sum(
            (1.0 if i['direction'] == direction else -1.0)
            * i['ownership_score']
            * (i['volume'] / total_volume)
            for i in insiders
        )
    # How many more insiders agree than disagree with this direction
    net_count = len(aligned) - len(opposed)
    # What fraction of the cap do we reach (0-1), saturates at CLUSTER_CAP
    breadth = max(min(net_count / config.CLUSTER_CAP, 1.0), 0.0)
    # How senior are the insiders weighted by how much they traded, normalized against CEO max
    quality = max(weighted_sum / max_ownership_score(), 0.0)
    # Are aligned trades accelerating? Only applies when there's a cluster (2+)
    velocity = calculate_cluster_velocity(aligned, datetime.now())
    score = round(min(breadth * quality * velocity, 1.0), 3)

    return {
        'score': score,
        'aligned_insiders': len(aligned),
        'opposed_insiders': len(opposed),
        'weighted_sum': round(weighted_sum, 3),
        'velocity': velocity,
        'insiders': insiders,
    }


def score_filing(filing: dict, peer_filings: list[dict] | None = None) -> dict:
    return {
        'direction': determine_direction(filing),
        'cluster': calculate_cluster_score(filing, peer_filings),
        'conviction': calculate_conviction_score(filing),
    }
