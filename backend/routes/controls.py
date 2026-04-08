from flask import Blueprint, jsonify, request
from config import Config, config

controls_bp = Blueprint('controls', __name__)

TRANSACTION_CODES = {
    'P': 'Open market purchase',
    'S': 'Open market sale',
    'A': 'Grant or award',
    'D': 'Sale back to issuer',
    'F': 'Tax withholding',
    'M': 'Exercise or conversion of derivative',
    'G': 'Gift',
    'C': 'Conversion of derivative',
    'E': 'Expiration of short derivative',
    'H': 'Expiration of long derivative',
    'I': 'Discretionary transaction',
    'J': 'Other acquisition or disposition',
    'K': 'Equity swap',
    'L': 'Small acquisition',
    'U': 'Tender of shares',
    'W': 'Acquisition or disposition by will or laws of descent',
    'X': 'Exercise of in-the-money derivative',
    'Z': 'Deposit or withdrawal from voting trust',
}


@controls_bp.route('/controls/transaction-codes', methods=['GET'])
def get_transaction_codes():
    return jsonify({
        'codes': TRANSACTION_CODES,
        'allowed': sorted(config.ALLOWED_TRANSACTION_CODES),
    })


@controls_bp.route('/controls/transaction-codes', methods=['PUT'])
def set_transaction_codes():
    data = request.get_json()
    codes = data.get('allowed', [])
    config.ALLOWED_TRANSACTION_CODES = set(codes)
    return jsonify({
        'allowed': sorted(config.ALLOWED_TRANSACTION_CODES),
    })


@controls_bp.route('/controls/filter-10b5-1', methods=['GET'])
def get_filter_10b5_1():
    return jsonify({'enabled': config.FILTER_10B5_1})


@controls_bp.route('/controls/filter-10b5-1', methods=['PUT'])
def set_filter_10b5_1():
    data = request.get_json()
    config.FILTER_10B5_1 = data.get('enabled', True)
    return jsonify({'enabled': config.FILTER_10B5_1})


@controls_bp.route('/controls/filter-direct-ownership', methods=['GET'])
def get_filter_direct_ownership():
    return jsonify({'enabled': config.FILTER_DIRECT_OWNERSHIP})


@controls_bp.route('/controls/filter-direct-ownership', methods=['PUT'])
def set_filter_direct_ownership():
    data = request.get_json()
    config.FILTER_DIRECT_OWNERSHIP = data.get('enabled', True)
    return jsonify({'enabled': config.FILTER_DIRECT_OWNERSHIP})


@controls_bp.route('/controls/min-transaction-value', methods=['GET'])
def get_min_transaction_value():
    return jsonify({'value': config.MIN_TRANSACTION_VALUE})


@controls_bp.route('/controls/min-transaction-value', methods=['PUT'])
def set_min_transaction_value():
    data = request.get_json()
    config.MIN_TRANSACTION_VALUE = max(0, int(data.get('value', 5000)))
    return jsonify({'value': config.MIN_TRANSACTION_VALUE})


OWNERSHIP_TITLES = {
    'ceo': 'CEO',
    'cfo': 'CFO',
    'president': 'President',
    'coo': 'COO',
    'cto': 'CTO',
    'vp': 'VP',
    'director': 'Director',
    'tenpercentowner': '10% Owner',
    'other': 'Other',
}


DEFAULT_OWNERSHIP_SCORES = Config().OWNERSHIP_SCORES


@controls_bp.route('/controls/ownership-scores', methods=['GET'])
def get_ownership_scores():
    return jsonify({
        'titles': OWNERSHIP_TITLES,
        'scores': config.OWNERSHIP_SCORES,
        'defaults': DEFAULT_OWNERSHIP_SCORES,
    })


@controls_bp.route('/controls/ownership-scores', methods=['PUT'])
def set_ownership_scores():
    data = request.get_json()
    scores = data.get('scores', {})
    config.OWNERSHIP_SCORES = {
        k: max(0.0, min(1.0, float(v)))
        for k, v in scores.items()
        if k in OWNERSHIP_TITLES
    }
    return jsonify({'scores': config.OWNERSHIP_SCORES})


@controls_bp.route('/controls/scoring-window', methods=['GET'])
def get_scoring_window():
    return jsonify({'value': config.SCORING_WINDOW})


@controls_bp.route('/controls/scoring-window', methods=['PUT'])
def set_scoring_window():
    data = request.get_json()
    config.SCORING_WINDOW = max(1, int(data.get('value', 30)))
    return jsonify({'value': config.SCORING_WINDOW})


@controls_bp.route('/controls/cluster-cap', methods=['GET'])
def get_cluster_cap():
    return jsonify({'value': config.CLUSTER_CAP})


@controls_bp.route('/controls/cluster-cap', methods=['PUT'])
def set_cluster_cap():
    data = request.get_json()
    config.CLUSTER_CAP = max(1, int(data.get('value', 5)))
    return jsonify({'value': config.CLUSTER_CAP})
