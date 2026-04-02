from flask import Flask, jsonify


def register_routes(app: Flask):

    @app.route('/health', methods=['GET'])
    def health():
        return jsonify({'status': 'ok'})
