from flask import Blueprint, jsonify
from backend.utils.errors import handle_exceptions
from backend import scraper_loop

filings_bp = Blueprint('filings', __name__)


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
