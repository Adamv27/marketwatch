from pydantic import BaseModel
from datetime import timedelta

class Config(BaseModel):
    MAX_REQUESTS_PER_SECOND: int = 10
    POLL_INTERVAL: int = 30
    FILINGS_PER_POLL: int = 10
    FILINGS_PER_PARSE: int = 100

    USE_LOCAL_DATA: bool = False
    SAVE_FILINGS_TO_LOCAL: bool = False

    FILINGS_TTL: timedelta = timedelta(minutes=5)


config = Config()
