import threading

import pytest
from pymongo.errors import DuplicateKeyError

from backend import scraper_loop, scraping
from backend.models import RecentFilingEntry
from backend.utils import mongo
from test.test_filtering import make_filing


URL_STORED = "https://www.sec.gov/Archives/edgar/data/1/0000000001-26-000001.txt"
URL_NEW = "https://www.sec.gov/Archives/edgar/data/2/0000000002-26-000002.txt"


def entry(url: str) -> RecentFilingEntry:
    return RecentFilingEntry(form_type="4", data_url=url, accepted_date="2026-12-2110:00:00")


@pytest.fixture(autouse=True)
def reset_scraper_state(monkeypatch):
    scraper_loop._seen_urls.clear()
    scraper_loop._retries.clear()
    scraper_loop._stats.update(filings_processed=0, errors=0)
    monkeypatch.setattr(scraper_loop.config, "MAX_REQUESTS_PER_SECOND", 1_000_000)
    yield
    scraper_loop.stop()
    scraper_loop._seen_urls.clear()
    scraper_loop._retries.clear()


@pytest.fixture
def fake_pipeline(monkeypatch):
    """Patch out SEC and Mongo; record which URLs were fetched and stored."""
    calls = {"fetched": [], "stored": []}

    def get_filing_data(e):
        calls["fetched"].append(e.data_url)
        return make_filing()

    def store_filing_model(model):
        calls["stored"].append(model)
        return True

    monkeypatch.setattr(scraper_loop, "get_recent_filings", lambda count: [entry(URL_STORED), entry(URL_NEW)])
    monkeypatch.setattr(scraper_loop, "get_filing_data", get_filing_data)
    monkeypatch.setattr(scraper_loop, "filing_passes_filters", lambda model: True)
    monkeypatch.setattr(scraper_loop, "store_filing_model", store_filing_model)
    return calls


def test_restart_does_not_refetch_filings_already_in_mongo(monkeypatch, fake_pipeline):
    # Fresh process: the in-memory set is empty but Mongo already has URL_STORED.
    monkeypatch.setattr(scraper_loop, "get_stored_data_urls", lambda: {URL_STORED})

    scraper_loop._seed_seen_urls()
    scraper_loop._poll_once(threading.Event())

    assert fake_pipeline["fetched"] == [URL_NEW]
    assert len(fake_pipeline["stored"]) == 1


def test_seed_failure_still_polls(monkeypatch, fake_pipeline):
    def broken():
        raise RuntimeError("mongo down")

    monkeypatch.setattr(scraper_loop, "get_stored_data_urls", broken)

    scraper_loop._seed_seen_urls()
    scraper_loop._poll_once(threading.Event())

    assert fake_pipeline["fetched"] == [URL_STORED, URL_NEW]


def test_duplicate_store_is_not_counted_as_processed(monkeypatch, fake_pipeline):
    monkeypatch.setattr(scraper_loop, "store_filing_model", lambda model: False)

    scraper_loop._poll_once(threading.Event())

    assert scraper_loop._stats["filings_processed"] == 0
    assert scraper_loop._stats["errors"] == 0


def test_store_filing_model_skips_duplicate(monkeypatch):
    class FakeFilings:
        def __init__(self):
            self.urls = set()

        def insert_one(self, doc):
            url = doc["primary_document"]["data_url"]
            if url in self.urls:
                raise DuplicateKeyError("E11000 duplicate key")
            self.urls.add(url)

    class FakeDb:
        filings = FakeFilings()

    monkeypatch.setattr(mongo, "db", FakeDb())

    assert mongo.store_filing_model(make_filing()) is True
    assert mongo.store_filing_model(make_filing()) is False


def test_restart_after_slow_stop_does_not_revive_old_thread(monkeypatch):
    # Stand-in for a poller stuck in a request: it only exits once its stop event is set.
    monkeypatch.setattr(scraper_loop, "_polling_loop", lambda stop_event: stop_event.wait())

    scraper_loop.start()
    first_event, first_thread = scraper_loop._stop_event, scraper_loop._thread
    scraper_loop.stop()
    scraper_loop.start()

    assert first_event.is_set()
    assert scraper_loop._stop_event is not first_event
    assert not scraper_loop._stop_event.is_set()
    first_thread.join(timeout=1)
    assert not first_thread.is_alive()


@pytest.mark.parametrize("status, body", [(403, "<html>Request Rate Threshold Exceeded</html>"), (200, "<html></html>")])
def test_non_filing_response_raises_fetch_error(monkeypatch, status, body):
    response = scraping.requests.Response()
    response.status_code = status
    response._content = body.encode()
    monkeypatch.setattr(scraping.requests, "get", lambda *args, **kwargs: response)

    with pytest.raises(scraping.FilingFetchError, match=f"HTTP {status}"):
        scraping.get_filing_data(entry(URL_NEW))


def test_failed_fetch_is_retried_after_leaving_the_recent_list(monkeypatch, fake_pipeline):
    succeed = scraper_loop.get_filing_data

    def fail(e):
        raise scraping.FilingFetchError("HTTP 403")

    monkeypatch.setattr(scraper_loop, "get_recent_filings", lambda count: [entry(URL_NEW)])
    monkeypatch.setattr(scraper_loop, "get_filing_data", fail)
    scraper_loop._poll_once(threading.Event())

    monkeypatch.setattr(scraper_loop, "get_recent_filings", lambda count: [])
    monkeypatch.setattr(scraper_loop, "get_filing_data", succeed)
    scraper_loop._poll_once(threading.Event())
    scraper_loop._poll_once(threading.Event())

    assert fake_pipeline["fetched"] == [URL_NEW]
    assert len(fake_pipeline["stored"]) == 1
    assert scraper_loop._stats["errors"] == 0


def test_fetch_retries_are_capped(monkeypatch, fake_pipeline):
    attempts = []

    def fail(e):
        attempts.append(e.data_url)
        raise scraping.FilingFetchError("HTTP 404")

    monkeypatch.setattr(scraper_loop, "get_recent_filings", lambda count: [entry(URL_NEW)])
    monkeypatch.setattr(scraper_loop, "get_filing_data", fail)
    for _ in range(scraper_loop._MAX_FETCH_ATTEMPTS + 2):
        scraper_loop._poll_once(threading.Event())

    assert len(attempts) == scraper_loop._MAX_FETCH_ATTEMPTS
    assert scraper_loop._stats["errors"] == 1
