import itertools
import os
import requests
from datetime import datetime
from functools import lru_cache

from backend.utils.mongo import get_cached_prices, store_cached_prices


_api_keys = [k.strip() for k in os.getenv('ALPHA_VANTAGE_API_KEY', '').split(',') if k.strip()]
_key_cycle = itertools.cycle(_api_keys) if _api_keys else None


def _next_key() -> str:
    return next(_key_cycle)


@lru_cache(maxsize=128)
def _fetch_daily_series(ticker: str) -> dict[str, dict]:
        cached = get_cached_prices(ticker)
        if cached is not None:
            return cached

        if _key_cycle is None:
            return {}

        url = 'https://www.alphavantage.co/query'
        params = {
            'function': 'TIME_SERIES_DAILY',
            'symbol': ticker,
            'outputsize': 'compact',
            'apikey': _next_key(),
        }

        response = requests.get(url, params=params, timeout=10)
        data = response.json()

        time_series = data.get('Time Series (Daily)', {})
        if time_series:
            store_cached_prices(ticker, time_series)
        return time_series


def get_past_closes(ticker: str, filing_date: datetime, lookback: int = 30) -> list[float]:
        time_series = _fetch_daily_series(ticker)

        price_data = [
            (datetime.strptime(date_str, "%Y-%m-%d"), float(day_data['4. close']))
            for date_str, day_data in time_series.items()
        ]
        price_data = price_data[::-1]

        filing_index = None
        for i, (date, _) in enumerate(price_data):
            if date.date() <= filing_date.date():
                filing_index = i

        if filing_index is None:
            return []

        slice_start = max(filing_index - lookback + 1, 0)
        selected = price_data[slice_start:filing_index + 1]
        return [close for _, close in selected]


if __name__ == '__main__':
    from dotenv import load_dotenv
    load_dotenv()
    _api_keys = [k.strip() for k in os.getenv('ALPHA_VANTAGE_API_KEY', '').split(',') if k.strip()]
    _key_cycle = itertools.cycle(_api_keys) if _api_keys else None
    print(get_past_closes('AAPL', datetime.now(), lookback=30))