import threading
import time
import logging
from backend.scraping import FilingFetchError, get_recent_filings, get_filing_data
from backend.models import RecentFilingEntry
from backend.filtering import filing_passes_filters
from backend.utils.mongo import store_filing_model, get_all_filings, get_stored_data_urls
from config import config

_log = logging.getLogger(__name__)

_lock = threading.Lock()
# Each polling thread gets its own stop event, so start() after a slow stop() can't
# revive a thread that is still finishing its last request.
_stop_event = threading.Event()
_thread: threading.Thread | None = None
_seen_urls: set[str] = set()
# Filings SEC failed to return, retried on later polls: url -> (entry, failed attempts)
_retries: dict[str, tuple[RecentFilingEntry, int]] = {}
_MAX_FETCH_ATTEMPTS = 5
_stats = {
    "filings_processed": 0,
    "errors": 0,
}


def _seed_seen_urls():
    """Load filings already in Mongo so a restart doesn't fetch and store them again."""
    try:
        stored = get_stored_data_urls()
    except Exception as e:
        _log.error(f"Could not load stored filings, relying on the unique index: {e}")
        return
    with _lock:
        _seen_urls.update(stored)


def _handle_fetch_failure(entry: RecentFilingEntry, error: FilingFetchError):
    with _lock:
        attempts = _retries.get(entry.data_url, (entry, 0))[1] + 1
        if attempts < _MAX_FETCH_ATTEMPTS:
            _retries[entry.data_url] = (entry, attempts)
        else:
            _retries.pop(entry.data_url, None)
            _stats["errors"] += 1

    if attempts < _MAX_FETCH_ATTEMPTS:
        _log.warning(f"Could not fetch {entry.data_url} (attempt {attempts}), will retry: {error}")
    else:
        _log.error(f"Giving up on {entry.data_url} after {attempts} attempts: {error}")


def _poll_once(stop_event: threading.Event):
    entries = get_recent_filings(config.FILINGS_PER_POLL)

    with _lock:
        new_entries = [entry for entry, _ in _retries.values()]
        for entry in entries:
            if entry.data_url not in _seen_urls:
                _seen_urls.add(entry.data_url)
                new_entries.append(entry)

    for entry in new_entries:
        if stop_event.is_set():
            break
        try:
            model = get_filing_data(entry)
            with _lock:
                _retries.pop(entry.data_url, None)
            if model is not None and filing_passes_filters(model):
                if store_filing_model(model):
                    with _lock:
                        _stats["filings_processed"] += 1
        except FilingFetchError as e:
            _handle_fetch_failure(entry, e)
        except Exception as e:
            _log.exception(f"Error processing {entry.data_url}: {e}")
            with _lock:
                _retries.pop(entry.data_url, None)
                _stats["errors"] += 1

        time.sleep(1 / config.MAX_REQUESTS_PER_SECOND)


def _polling_loop(stop_event: threading.Event):
    _seed_seen_urls()
    while not stop_event.is_set():
        try:
            _poll_once(stop_event)
        except Exception as e:
            _log.error(f"Polling loop error: {e}")

        stop_event.wait(timeout=config.POLL_INTERVAL)


def start() -> dict:
    global _thread, _stop_event
    with _lock:
        if _thread is not None and _thread.is_alive():
            return {"status": "already_running"}
        _stop_event = threading.Event()
        _thread = threading.Thread(target=_polling_loop, args=(_stop_event,), daemon=True)
        _thread.start()
        return {"status": "started"}


def stop() -> dict:
    global _thread
    with _lock:
        if _thread is None or not _thread.is_alive():
            return {"status": "not_running"}
        thread, stop_event = _thread, _stop_event
    stop_event.set()
    thread.join(timeout=5)
    with _lock:
        _thread = None
        return {"status": "stopped"}


def get_status() -> dict:
    with _lock:
        return {
            "is_active": _thread is not None and _thread.is_alive(),
            "filings_processed": _stats["filings_processed"],
            "errors": _stats["errors"],
            "seen_count": len(_seen_urls),
        }


def get_parsed_filings() -> list:
    return get_all_filings()
