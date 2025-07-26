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


