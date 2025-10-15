from pydantic import BaseModel

class Config(BaseModel):
    MAX_REQUESTS_PER_SECOND: int = 10

    USE_LOCAL_DATA: bool = False
    SAVE_FILINGS_TO_LOCAL: bool = False


config = Config()
