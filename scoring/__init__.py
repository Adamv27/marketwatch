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

def calculate_rsi(ticker: str, filing_date: datetime) -> float:
    #track price changes over past 14 days
    #cacluclate daily price change

    return 0.0




