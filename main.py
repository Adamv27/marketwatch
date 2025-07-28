import os
import time
from datetime import datetime
from scoring import calculate_dip_score
from models import FilingData
from scoring import calculate_dip_score
from scraping import get_recent_filings, get_filing_data
from api import get_real_time_data, get_company_news, get_earnings_calendar
from filtering import should_store_filing
from datetime import datetime
from utils.errors import handle_exceptions


MAX_REQUESTS_PER_SECOND = 10
USE_LOCAL_DATA = False 


def dump_models_to_local(models):
    for index, model in enumerate(models):
        name = model.company_name.strip().replace(" ", "_").replace("/", "_")
        file_path = f'modeldata/{name}_{index}.json'
        with open(file_path, 'w') as f:
            f.write(model.model_dump_json(indent=2))


def load_models_from_local():
    models = []
    for file in os.listdir('modeldata'):
        with open(f'modeldata/{file}', 'r') as f:
            models.append(FilingData.model_validate_json(f.read()))
    return models


def get_models_from_recent_filings():
    recent_filings = get_recent_filings()
    models = []
    for filing in recent_filings:
        model = get_filing_data(filing)
        if model is None:
            continue
        models.append(model)
        print(f'Successfully parsed filing: {model.company_name}')
        time.sleep(1 / MAX_REQUESTS_PER_SECOND)
    
    return models



@handle_exceptions
def main():
    if USE_LOCAL_DATA:
        models = load_models_from_local()
    else:
        models = load_models_from_local()
    
    #dump_models_to_local(models)

    print('\nFILTERING' + '-' * 50 + '\n')
    for model in models:
        if should_store_filing(model):
            print('STORING FILING')
    
    #print(get_real_time_data(model.company.company_conformed_name))


    score = calculate_dip_score("AAPL", datetime(2025, 7, 25))
    print(score)

if __name__ == '__main__':
    main()

    
    # Potential important metrics for context around buys and sales
    # print(get_company_news('AAPL', '2025-06-01', '2025-06-01'))
    # print(get_earnings_calendar('2021-06-10','2021-06-30','AAPL'))