import logging
import os
from pymongo import MongoClient
from pymongo.errors import DuplicateKeyError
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
        _remove_duplicate_filings()
        db.command({
            'collMod': 'filings',
            'index': {
                'keyPattern': {'accepted_date': 1},
                'expireAfterSeconds': ttl_seconds,
            },
        })

    # One document per filing, whatever happens to the scraper's in-memory state.
    db.filings.create_index('primary_document.data_url', unique=True)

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


def _remove_duplicate_filings():
    """Keep the oldest copy of each filing so the unique data_url index can be built."""
    duplicates = db.filings.aggregate([
        {'$sort': {'_id': 1}},
        {'$group': {'_id': '$primary_document.data_url', 'ids': {'$push': '$_id'}, 'count': {'$sum': 1}}},
        {'$match': {'count': {'$gt': 1}}},
    ])
    extra_ids = [doc_id for group in duplicates for doc_id in group['ids'][1:]]
    if extra_ids:
        db.filings.delete_many({'_id': {'$in': extra_ids}})
        _log.warning(f"Removed {len(extra_ids)} duplicate filing documents")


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


def store_filing_model(model: FilingData) -> bool:
    """Insert a filing. Returns False if a filing with the same data_url is already stored."""
    try:
        db.filings.insert_one(model.model_dump())
    except DuplicateKeyError:
        _log.info(f"Skipping already stored filing: {model.primary_document.data_url}")
        return False
    _log.info(f"Storing filing: {model.company_name} ({model.primary_document.trading_symbol})")
    return True


def get_stored_data_urls() -> set[str]:
    return set(db.filings.distinct('primary_document.data_url'))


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