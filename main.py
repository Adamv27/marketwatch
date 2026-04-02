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

def main():
    app = create_app()
    app.run(debug=True)
    

if __name__ == '__main__':
    main()
