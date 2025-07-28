from ast import mod
import time
from scoring import calculate_dip_score
from scraping import get_recent_filings, get_filing_data
from api import get_real_time_data, get_company_news, get_earnings_calendar
from filtering import should_store_filing
from datetime import datetime
from utils.errors import handle_exceptions


MAX_REQUESTS_PER_SECOND = 10


@handle_exceptions
def main():
    recent_filings = get_recent_filings()

    models = []
    
    for filing in recent_filings:
        model = get_filing_data(filing)
        if model is None:
            continue
        models.append(model)
        print(f'Successfully parsed filing: {model.company_name}')
        time.sleep(1 / MAX_REQUESTS_PER_SECOND)

    print('\nFILTERING' + '-' * 50 + '\n')
    for model in models:
        if should_store_filing(model):
            print('STORING FILING')
    
    #print(get_real_time_data(model.company.company_conformed_name))


    # score = calculate_dip_score("AAPL", datetime(2025, 7, 25))
    # print(score)

if __name__ == '__main__':
    main()

    
    # Potential important metrics for context around buys and sales
    # print(get_company_news('AAPL', '2025-06-01', '2025-06-01'))
    # print(get_earnings_calendar('2021-06-10','2021-06-30','AAPL'))