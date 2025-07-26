from scraping import get_recent_filings, get_filing_data

from API import get_real_time_data, get_company_news, get_earnings_calendar


if __name__ == '__main__':
    recent_filings = get_recent_filings()
    model = get_filing_data(recent_filings[0])
    print(get_real_time_data('AAPL'))

    print(model)

    # for filing in recent_filings:
    #     if filing.form_type == '4':
    #         filing_data = get_filing_data(filing)
    #         print(filing_data)



    # Potential important metrics for context around buys and sales
    # print(get_company_news('AAPL', '2025-06-01', '2025-06-01'))
    # print(get_earnings_calendar('2021-06-10','2021-06-30','AAPL'))