import logging
import os
from pymongo import MongoClient
from backend.models import FilingData
from config import config

_log = logging.getLogger(__name__)

client = MongoClient(os.getenv("MONGO_URI", "mongodb://localhost:27017"))
db = client['filing-database']


def setup_mongo():
    ttl_seconds = int(config.FILINGS_TTL.total_seconds())

    if 'filings' not in db.list_collection_names():
        db.create_collection('filings')
        db.filings.create_index('primary_document.trading_symbol')
        db.filings.create_index('accepted_date', expireAfterSeconds=ttl_seconds)
    else:
        db.command({
            'collMod': 'filings',
            'index': {
                'keyPattern': {'accepted_date': 1},
                'expireAfterSeconds': ttl_seconds,
            },
        })

    if 'price_cache' not in db.list_collection_names():
        db.create_collection('price_cache')
        db.price_cache.create_index('ticker', unique=True)
        db.price_cache.create_index('fetched_at', expireAfterSeconds=config.PRICE_CACHE_TTL)
    else:
        db.command({
            'collMod': 'price_cache',
            'index': {
                'keyPattern': {'fetched_at': 1},
                'expireAfterSeconds': config.PRICE_CACHE_TTL,
            },
        })


def get_cached_prices(ticker: str) -> dict[str, dict] | None:
    doc = db.price_cache.find_one({'ticker': ticker})
    if doc is None:
        return None
    return doc['time_series']


def store_cached_prices(ticker: str, time_series: dict[str, dict]):
    from datetime import datetime, timezone
    db.price_cache.update_one(
        {'ticker': ticker},
        {'$set': {'time_series': time_series, 'fetched_at': datetime.now(timezone.utc)}},
        upsert=True,
    )


def store_filing_model(model: FilingData):
    _log.info(f"Storing filing: {model.company_name} ({model.primary_document.trading_symbol})")
    db.filings.insert_one(model.model_dump())


def _doc_to_model(doc: dict) -> FilingData:
    doc.pop('_id', None)
    return FilingData(**doc)


def get_all_filings() -> list[FilingData]:
    return [_doc_to_model(doc) for doc in db.filings.find().sort('accepted_date', -1)]


def get_filings_by_ticker(ticker: str, days: int | None = None) -> list[FilingData]:
    query = {'primary_document.trading_symbol': ticker}
    if days is not None:
        from datetime import datetime, timedelta, timezone
        query['accepted_date'] = {'$gte': datetime.now(timezone.utc) - timedelta(days=days)}
    return [_doc_to_model(doc) for doc in db.filings.find(query).sort('accepted_date', -1)]