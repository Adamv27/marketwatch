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


def calculate_dip_score(ticker: str, filing_date: datetime) -> float:
    url = 'https://www.alphavantage.co/query'
    params = {
        'function': 'TIME_SERIES_DAILY',
        'symbol': ticker,
        'outputsize': 'compact',
        'apikey': alpha_vantage_key
    }

    response = requests.get(url, params=params)
    data = response.json()

    time_series = data.get('Time Series (Daily)')
    if not time_series:
        _log.warning(f'No data found for ticker: {ticker}')
        return 0.0

    price_data = [
        (datetime.strptime(date_str, "%Y-%m-%d"), float(day_data['4. close']))
        for date_str, day_data in time_series.items()
    ]
    price_data = price_data[::-1]

    print(price_data)

    # Find the closest available trading day on or before the filing date
    filing_price = None
    filing_index = None

    for i, (date, close) in enumerate(price_data):
        if date.date() <= filing_date.date():
            filing_price = close
            filing_index = i
            
    if filing_price is None or filing_index is None:
        _log.warning(f'No matching or earlier trading day for {ticker} filing date: {filing_date}')
        return 0.0

    print(filing_index)
    prior_30_closes = [
        close for _, close in price_data[max(0, filing_index - 30):filing_index]
    ]

    print('prior 30 closes')
    print(prior_30_closes)

    if len(prior_30_closes) < 10:  # Allow a lower bound fallback
        _log.warning(f'Not enough prior trading days for {ticker}')
        return 0.0

    high_30 = max(prior_30_closes)

    if high_30 == 0:
        return 0.0

    dip_score = (high_30 - filing_price) / high_30
    _log.info(f'dip score for {ticker} on {filing_date.strftime("%Y-%m-%d")}: {dip_score:.3f}')

    return round(min(max(dip_score, 0), 1), 3)

def calculate_ownership_score(title:str) -> float:




    return 0.0




