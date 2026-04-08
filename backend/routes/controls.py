from flask import Blueprint, jsonify, request
from config import config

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
