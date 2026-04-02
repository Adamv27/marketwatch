from flask import Flask
from flask_cors import CORS


def create_app():
    app = Flask(__name__)
    CORS(app)

    from backend.routes.health import health_bp
    from backend.routes.filings import filings_bp
    app.register_blueprint(health_bp)
    app.register_blueprint(filings_bp)

    return app
