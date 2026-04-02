from flask import Flask, jsonify
from backend.scraping import get_recent_filings


def register_routes(app: Flask):

    @app.route('/health', methods=['GET'])
    def health():
        return jsonify({'status': 'ok'})

    @app.route('/filings/recent', methods=['GET'])
    def recent_filings():
        filings = get_recent_filings()
        return jsonify([f.model_dump() for f in filings])
