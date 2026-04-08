import logging
from pymongo import MongoClient
from backend.models import FilingData
from config import config

_log = logging.getLogger(__name__)

client = MongoClient("mongodb://localhost:27017")
db = client['filing-database']


def setup_mongo():
    ttl_seconds = int(config.FILINGS_TTL.total_seconds())

    if 'filings' not in db.list_collection_names():
        db.create_collection('filings')
        db.filings.create_index('primary_document.trading_symbol')
        db.filings.create_index('accepted_date', expireAfterSeconds=ttl_seconds)
        return

    db.command({
        'collMod': 'filings',
        'index': {
            'keyPattern': {'accepted_date': 1},
            'expireAfterSeconds': ttl_seconds,
        },
    })


def store_filing_model(model: FilingData):
    _log.info(f"Storing filing: {model.company_name} ({model.primary_document.trading_symbol})")
    db.filings.insert_one(model.model_dump())


def get_all_filings() -> list[dict]:
    return list(db.filings.find().sort('accepted_date', -1))


def get_filings_by_ticker(ticker: str, days: int | None = None) -> list[dict]:
    query = {'primary_document.trading_symbol': ticker}
    if days is not None:
        from datetime import datetime, timedelta
        query['accepted_date'] = {'$gte': datetime.utcnow() - timedelta(days=days)}
    return list(db.filings.find(query).sort('accepted_date', -1))