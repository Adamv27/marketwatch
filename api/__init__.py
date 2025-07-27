import requests;
from dotenv import load_dotenv;
import finnhub;
import os;

load_dotenv()
mvd_API_Key = os.getenv('matt_API_Key')
finnhub_client_MVD = finnhub.Client(api_key=mvd_API_Key)

def get_real_time_data(ticker: str):
    real_time_data = finnhub_client_MVD.quote(ticker)
    return real_time_data

def get_company_news(ticker: str, from_date: str, to_date: str):
    return finnhub_client_MVD.company_news(ticker, _from=from_date, to=to_date)

def get_earnings_calendar(from_date:str, to_date: str, ticker: str):
    return finnhub_client_MVD.earnings_calendar(_from=from_date, to=to_date, symbol=ticker)
