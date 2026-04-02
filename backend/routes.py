import time
import logging
from flask import Flask, jsonify
from backend.scraping import get_recent_filings, get_filing_data
from backend.utils.errors import handle_exceptions
from config import config

_log = logging.getLogger(__name__)


def register_routes(app: Flask):

    @app.route('/health', methods=['GET'])
    def health():
        return jsonify({'status': 'ok'})

    @app.route('/filings/parse', methods=['POST'])
    @handle_exceptions
    def parse_recent_filings():
        recent_filings = get_recent_filings()
        models = []
        for filing in recent_filings:
            model = get_filing_data(filing)
            if model is None:
                continue
            models.append(model)
            _log.info(f'Successfully parsed filing: {model.company_name}')
            time.sleep(1 / config.MAX_REQUESTS_PER_SECOND)

        return jsonify([m.model_dump(mode='json') for m in models])
