from pydantic import BaseModel
from datetime import timedelta

class Config(BaseModel):
    MAX_REQUESTS_PER_SECOND: int = 10
    POLL_INTERVAL: int = 30
    FILINGS_PER_POLL: int = 10

    USE_LOCAL_DATA: bool = False
    SAVE_FILINGS_TO_LOCAL: bool = False

    FILINGS_TTL: timedelta = timedelta(days=30)

    ALLOWED_TRANSACTION_CODES: set[str] = {'P', 'S'}


config = Config()
