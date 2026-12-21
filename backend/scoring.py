import logging
import math
from datetime import datetime 

from backend.utils.alpha_vantage import get_past_closes
from backend.models import FilingData
from backend.utils.mongo import get_filings_by_ticker
from backend.utils.sectors import SECTOR_LABELS, seasonality_for, sic_to_sector
from config import config


_log = logging.getLogger(__name__)


def calculate_dip_score(filing: FilingData) -> float:
    ticker = filing.primary_document.trading_symbol
    filing_date = _earliest_transaction_date(filing)
    if filing_date is None:
        return 0.0

    prior_closes = get_past_closes(ticker, filing_date, lookback=31)

    if not prior_closes:
        print('empty prior closes')
        return 0.0

    filing_price = prior_closes[-1]
    prior_30 = prior_closes[:-1]
    high_30 = max(prior_30)
    pct_drop = max((high_30 - filing_price) / high_30, 0.0)
    dip_score = 1 - math.exp(-config.DIP_STEEPNESS * pct_drop)
    return round(dip_score, 3)


def calculate_ownership_score(title:str) -> float:
    return config.OWNERSHIP_SCORES.get(title, config.OWNERSHIP_SCORES.get('other', 0.0))

def calculate_rsi(filing: FilingData, period: int = 14) -> float | None:
    ticker = filing.primary_document.trading_symbol
    filing_date = _earliest_transaction_date(filing)
    if filing_date is None:
        return None

    past_14 = get_past_closes(ticker, filing_date, lookback=period + 1)

    if len(past_14) < period + 1:
        return None

    #RSI calculated using SMA,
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


def _ema_series(values: list[float], period: int) -> list[float]:
    if len(values) < period:
        return []

    multiplier = 2 / (period + 1)
    seed = sum(values[:period]) / period
    series = [seed]
    for value in values[period:]:
        series.append((value - series[-1]) * multiplier + series[-1])
    return series


def calculate_macd(filing: FilingData, fast: int = 12, slow: int = 26, signal: int = 9) -> dict | None:
    ticker = filing.primary_document.trading_symbol
    filing_date = _earliest_transaction_date(filing)
    if filing_date is None:
        return None

    # Pull extra history so the EMAs have time to stabilize past the SMA seed.
    lookback = slow + signal + 30
    closes = get_past_closes(ticker, filing_date, lookback=lookback)

    if len(closes) < slow + signal:
        return None

    fast_ema = _ema_series(closes, fast)
    slow_ema = _ema_series(closes, slow)

    # slow_ema begins (slow - fast) entries later than fast_ema; align by trimming.
    macd_line = [f - s for f, s in zip(fast_ema[slow - fast:], slow_ema)]
    if len(macd_line) < signal:
        return None

    signal_line = _ema_series(macd_line, signal)

    macd_value = macd_line[-1]
    signal_value = signal_line[-1]
    histogram = macd_value - signal_value

    prev_macd = macd_line[-2]
    prev_signal = signal_line[-2] if len(signal_line) >= 2 else signal_value
    prev_hist = prev_macd - prev_signal

    crossed_up = prev_hist <= 0 < histogram
    crossed_down = prev_hist >= 0 > histogram
    above_signal = histogram > 0
    above_zero = macd_value > 0

    if crossed_up:
        label = 'Bullish Crossover'
    elif crossed_down:
        label = 'Bearish Crossover'
    elif above_signal and above_zero:
        label = 'Bullish'
    elif above_signal and not above_zero:
        label = 'Bullish (recovering)'
    elif not above_signal and above_zero:
        label = 'Bearish (weakening)'
    else:
        label = 'Bearish'

    momentum = 'accelerating' if abs(histogram) > abs(prev_hist) else 'fading'

    # Aligned per-day series for plotting: macd_line is longer than signal_line by (signal - 1)
    macd_aligned = macd_line[signal - 1:]
    series = [
        {
            'macd': round(m, 4),
            'signal': round(s, 4),
            'histogram': round(m - s, 4),
        }
        for m, s in zip(macd_aligned, signal_line)
    ]

    return {
        'macd_line': round(macd_value, 4),
        'signal_line': round(signal_value, 4),
        'histogram': round(histogram, 4),
        'signal': label,
        'momentum': momentum,
        'series': series,
    }


def max_ownership_score():
    return max(config.OWNERSHIP_SCORES.values()) if config.OWNERSHIP_SCORES else 1.0


def transaction_volume(filing: FilingData) -> float:
    return sum(
        t.transaction_shares * t.transaction_price_per_share
        for t in filing.primary_document.non_derivative_transactions
        if t.transaction_code in ('P', 'S')
    )


def determine_direction(filing: FilingData) -> str | None:
    volume = {'P': 0.0, 'S': 0.0}
    for t in filing.primary_document.non_derivative_transactions:
        code = t.transaction_code
        if code in volume:
            volume[code] += t.transaction_shares * t.transaction_price_per_share
    if volume['P'] == 0.0 and volume['S'] == 0.0:
        return None
    if volume['P'] == volume['S']:
        return None
    return 'P' if volume['P'] > volume['S'] else 'S'


def calculate_conviction_score(filing: FilingData) -> dict:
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
        (t for t in filing.primary_document.non_derivative_transactions
         if t.transaction_code in ('P', 'S')),
        key=lambda t: t.transaction_date,
    )
    if not txns:
        return zero

    # Dominant-direction transactions for dollar volume and VWAP
    dir_txns = [t for t in txns if t.transaction_code == direction]
    dollar_volume = sum(t.transaction_shares * t.transaction_price_per_share for t in dir_txns)
    dir_shares = sum(t.transaction_shares for t in dir_txns)

    if dir_shares == 0 or dollar_volume == 0:
        return zero

    # Volume Weighted Average Price - the average price paid per share across all transactions in the filing, weighted by how many shares were traded at each price
    vwap = dollar_volume / dir_shares

    # Chronologically last P/S transaction has the final shares_owned_following_transaction
    shares_after = txns[-1].shares_owned_following_transaction

    # Net share change across ALL P/S transactions in the filing
    purchased = sum(t.transaction_shares for t in txns if t.transaction_code == 'P')
    sold = sum(t.transaction_shares for t in txns if t.transaction_code == 'S')
    net_change = purchased - sold
    shares_before = max(shares_after - net_change, 0.0)

    prior_position_value = shares_before * vwap

    role = filing.primary_document.owner_relationship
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


def _earliest_transaction_date(filing: FilingData) -> datetime | None:
    dates = []
    for t in filing.primary_document.non_derivative_transactions:
        if t.transaction_code in ('P', 'S') and t.transaction_date:
            try:
                dates.append(datetime.strptime(t.transaction_date, '%Y-%m-%d'))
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


def calculate_cluster_score(
    filing: FilingData,
    peer_filings: list[FilingData] | None = None,
    now: datetime | None = None,
) -> dict:
    ticker = filing.primary_document.trading_symbol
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
    own_cik = filing.owner.cik
    own_role = filing.primary_document.owner_relationship
    own_volume = transaction_volume(filing)
    seen_ciks = {
        own_cik: {
            'cik': own_cik,
            'name': filing.owner.company_conformed_name,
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
        cik = peer.owner.cik
        if cik in seen_ciks:
            continue
        role = peer.primary_document.owner_relationship
        volume = transaction_volume(peer)
        seen_ciks[cik] = {
            'cik': cik,
            'name': peer.owner.company_conformed_name,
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
    velocity = calculate_cluster_velocity(aligned, now or datetime.now())
    score = round(min(breadth * quality * velocity, 1.0), 3)

    return {
        'score': score,
        'aligned_insiders': len(aligned),
        'opposed_insiders': len(opposed),
        'weighted_sum': round(weighted_sum, 3),
        'velocity': velocity,
        'insiders': insiders,
    }


_BIAS_LABELS = {
    2: ('strong tailwind', 'strong'),
    1: ('mild tailwind', 'mild'),
    0: ('neutral', 'neutral'),
    -1: ('mild headwind', 'mild'),
    -2: ('strong headwind', 'strong'),
}


def calculate_seasonality(filing: FilingData) -> dict:
    """Historical sector seasonality at the time of the filing.

    Context only — not folded into the composite score. Returns the sector
    classification, the calendar-month bias from the Almanac table, and
    whether the trade direction is moving with or against that bias.
    """
    sector_key = sic_to_sector(filing.company.standard_industrial_classification)
    reference_date = _earliest_transaction_date(filing) or filing.accepted_date
    month = reference_date.month
    bias = seasonality_for(sector_key, month)
    bias_value = bias['value']
    bias_label, strength = _BIAS_LABELS[bias_value]

    direction = determine_direction(filing)
    if bias_value == 0 or direction is None:
        alignment = 'n/a'
    elif (direction == 'P' and bias_value > 0) or (direction == 'S' and bias_value < 0):
        alignment = 'with'
    else:
        alignment = 'against'

    return {
        'sector': sector_key,
        'sector_label': SECTOR_LABELS[sector_key],
        'month': month,
        'bias_value': bias_value,
        'bias_label': bias_label,
        'strength': strength,
        'alignment': alignment,
        'note': bias['note'],
    }


def score_filing(filing: FilingData, peer_filings: list[FilingData] | None = None) -> dict:
    direction = determine_direction(filing)
    return {
        'direction': direction,
        'cluster': calculate_cluster_score(filing, peer_filings),
        'conviction': calculate_conviction_score(filing),
        'dip': calculate_dip_score(filing) if direction == 'P' else None,
        'rsi': calculate_rsi(filing),
        'macd': calculate_macd(filing),
        'seasonality': calculate_seasonality(filing),
    }
