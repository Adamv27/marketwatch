from pydantic import BaseModel
from datetime import timedelta

class Config(BaseModel):
    MAX_REQUESTS_PER_SECOND: int = 10
    POLL_INTERVAL: int = 30
    FILINGS_PER_POLL: int = 10
    SEC_REQUEST_TIMEOUT: int = 30

    USE_LOCAL_DATA: bool = False
    SAVE_FILINGS_TO_LOCAL: bool = False

    FILINGS_TTL: timedelta = timedelta(days=90)
    PRICE_CACHE_TTL: int = 86400

    ALLOWED_TRANSACTION_CODES: set[str] = {'P', 'S'}
    FILTER_10B5_1: bool = True
    MIN_TRANSACTION_VALUE: int = 5_000
    FILTER_DIRECT_OWNERSHIP: bool = True

    CLUSTER_CAP: int = 3
    SCORING_WINDOW: int = 30
    CONVICTION_DECAY: float = 3.0
    DIP_STEEPNESS: float = 5.0
    CONVICTION_VOLUME_BASELINE: int = 100_000

    OWNERSHIP_SCORES: dict[str, float] = {
        'ceo': 0.95,
        'cfo': 0.90,
        'president': 0.75,
        'coo': 0.75,
        'cto': 0.65,
        'vp': 0.50,
        'director': 0.40,
        'tenpercentowner': 0.30,
        'other': 0.20,
    }


config = Config()
