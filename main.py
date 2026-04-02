import logging
from dotenv import load_dotenv

from backend.utils.logging_config import setup_logging
from backend.utils.mongo import setup_mongo

from backend import create_app
from config import config


load_dotenv()
setup_logging()
setup_mongo()

_log = logging.getLogger(__name__)

"""
def dump_models_to_local(models):
    for index, model in enumerate(models):
        name = model.company_name.strip().replace(" ", "_").replace("/", "_")
        file_path = f'modeldata/{name}_{index}.json'
        with open(file_path, 'w') as f:
            f.write(model.model_dump_json(indent=2))
"""
            

"""
def load_models_from_local():
    models = []
    for file in os.listdir('modeldata'):
        with open(f'modeldata/{file}', 'r') as f:
            models.append(FilingData.model_validate_json(f.read()))
    return models
"""
    
""""
def get_models_from_recent_filings():
    recent_filings = get_recent_filings()
    models = []
    for filing in recent_filings:
        model = get_filing_data(filing)
        if model is None:
            continue
        models.append(model)

        _log.info(f'Successfully parsed filing: {model.company_name}')
        time.sleep(1 / config.MAX_REQUESTS_PER_SECOND)

    return models
"""

def main():
    app = create_app()
    app.run(debug=True)
    #if config.USE_LOCAL_DATA:
    #    models = load_models_from_local()
    #else:
    #    models = get_models_from_recent_filings()
    #    if config.SAVE_FILINGS_TO_LOCAL:
    #        dump_models_to_local(models)

    #for model in models:
    #    if should_store_filing(model):
    #        _log.info(f'{model.company_name} passed all filters')

    #print(get_real_time_data(model.company.company_conformed_name))
    #score = get_past_closes("AAPL", datetime(2025, 7, 25))

if __name__ == '__main__':
    main()
