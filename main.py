from scraping import get_recent_filings, get_filing_data

from API import get_real_time_data


if __name__ == '__main__':
    recent_filings = get_recent_filings()
    model = get_filing_data(recent_filings[0])
    print(get_real_time_data('AAPL'))

    print(model)

    # for filing in recent_filings:
    #     if filing.form_type == '4':
    #         filing_data = get_filing_data(filing)
    #         print(filing_data)