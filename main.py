from scraping import get_recent_filings, get_filing_data

from api import get_real_time_data, get_company_news, get_earnings_calendar
from filtering import should_store_filing


if __name__ == '__main__':
    recent_filings = get_recent_filings()
    filing_model = get_filing_data(recent_filings[0])

    if should_store_filing(filing_model):
        print(f'Storing filing {filing_model}')

    print(get_real_time_data('AAPL'))

    # Potential important metrics for context around buys and sales
    # print(get_company_news('AAPL', '2025-06-01', '2025-06-01'))
    # print(get_earnings_calendar('2021-06-10','2021-06-30','AAPL'))