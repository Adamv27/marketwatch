from collections import defaultdict

from flask import Blueprint, jsonify, request
from backend.utils.errors import handle_exceptions
from backend.utils.auth import require_auth
from backend.scoring import score_filing
from backend import scraper_loop

filings_bp = Blueprint('filings', __name__)


@filings_bp.route('/filings', methods=['GET'])
@require_auth
@handle_exceptions
def get_stored_filings():
    from backend.utils.mongo import get_all_filings
    filings = get_all_filings()
    return jsonify([f.model_dump() for f in filings])


@filings_bp.route('/filings/score', methods=['GET'])
@handle_exceptions
def get_filing_score():
    from backend.utils.mongo import get_all_filings
    data_url = request.args.get('data_url')
    if not data_url:
        return jsonify({'error': 'data_url parameter required'}), 400

    filings = get_all_filings()
    filing = next((f for f in filings if f.primary_document.data_url == data_url), None)
    if filing is None:
        return jsonify({'error': 'filing not found'}), 404

    ticker = filing.primary_document.trading_symbol
    peers = [f for f in filings if f.primary_document.trading_symbol == ticker]
    return jsonify(score_filing(filing, peer_filings=peers))


@filings_bp.route('/filings/start', methods=['POST'])
def start_scraping():
    return jsonify(scraper_loop.start())


@filings_bp.route('/filings/stop', methods=['POST'])
def stop_scraping():
    return jsonify(scraper_loop.stop())


@filings_bp.route('/filings/status', methods=['GET'])
def scraping_status():
    return jsonify(scraper_loop.get_status())
