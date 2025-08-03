import logging
import requests
import finnhub;
import os;
import time
from datetime import datetime, timedelta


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
    match title:
        case 'ceo':
            return .95
        case 'cfo':
            return .90
        case 'president' | 'COO':
            return .75
        case 'cto':
            return .65
        case 'vp':
            return .50
        #add case for financial vp
        case 'director':
            return .40
        case 'tenpercentowner':
            return .30
        case 'other':
            return .20
    return 0.0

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






