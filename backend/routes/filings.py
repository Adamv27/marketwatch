import time
import logging
from flask import Blueprint, jsonify
from backend.scraping import get_recent_filings, get_filing_data
from backend.utils.errors import handle_exceptions
from backend import scraper_loop
from config import config

_log = logging.getLogger(__name__)

filings_bp = Blueprint('filings', __name__)


@filings_bp.route('/filings/parse', methods=['POST'])
@handle_exceptions
def parse_recent_filings():
    recent_filings = get_recent_filings(config.FILINGS_PER_PARSE)
    models = []
    for filing in recent_filings:
        model = get_filing_data(filing)
        if model is None:
            continue
        models.append(model)
        _log.info(f'Successfully parsed filing: {model.company_name}')
        time.sleep(1 / config.MAX_REQUESTS_PER_SECOND)

    return jsonify([m.model_dump(mode='json') for m in models])


@filings_bp.route('/filings', methods=['GET'])
@handle_exceptions
def get_stored_filings():
    from backend.utils.mongo import get_all_filings
    filings = get_all_filings()
    for f in filings:
        f.pop('_id', None)
    return jsonify(filings)


@filings_bp.route('/filings/start', methods=['POST'])
def start_scraping():
    return jsonify(scraper_loop.start())


@filings_bp.route('/filings/stop', methods=['POST'])
def stop_scraping():
    return jsonify(scraper_loop.stop())


@filings_bp.route('/filings/status', methods=['GET'])
def scraping_status():
    return jsonify(scraper_loop.get_status())
