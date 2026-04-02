from pymongo import MongoClient
from backend.models import FilingData
from datetime import timedelta


client = MongoClient("mongodb://localhost:27017")
db = client['filing-database']


def setup_mongo():
    if 'filings' not in db.list_collection_names():
        db.create_collection('filings')
        db.filings.create_index('primary_document.trading_symbol')
        db.filings.create_index(
            'accepted_date',
            expireAfterSeconds=timedelta(weeks=2).total_seconds()
        )


def store_filing_model(model: FilingData):
    db.filings.insert_one(model.model_dump())


def get_filings_by_ticker(ticker: str):
    filings = db.filings.find({'primary_document.trading_symbol': ticker})
    return filings if filings.count() > 0 else [] 