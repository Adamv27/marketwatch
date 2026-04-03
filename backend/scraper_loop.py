import threading
import time
import logging
from backend.scraping import get_recent_filings, get_filing_data
from backend.filtering import filing_passes_filters
from backend.utils.mongo import store_filing_model, get_all_filings
from config import config

_log = logging.getLogger(__name__)

_lock = threading.Lock()
_stop_event = threading.Event()
_thread: threading.Thread | None = None
_seen_urls: set[str] = set()
_stats = {
    "filings_processed": 0,
    "errors": 0,
}


def _polling_loop():
    while not _stop_event.is_set():
        try:
            entries = get_recent_filings(config.FILINGS_PER_POLL)

            new_entries = []
            with _lock:
                for entry in entries:
                    if entry.data_url not in _seen_urls:
                        _seen_urls.add(entry.data_url)
                        new_entries.append(entry)

            for entry in new_entries:
                if _stop_event.is_set():
                    break
                try:
                    model = get_filing_data(entry)
                    if model is not None and filing_passes_filters(model):
                        store_filing_model(model)
                        with _lock:
                            _stats["filings_processed"] += 1
                        _log.info(f"Parsed filing: {model.company_name}")
                except Exception as e:
                    _log.error(f"Error processing {entry.data_url}: {e}")
                    with _lock:
                        _stats["errors"] += 1

                time.sleep(1 / config.MAX_REQUESTS_PER_SECOND)

        except Exception as e:
            _log.error(f"Polling loop error: {e}")

        _stop_event.wait(timeout=config.POLL_INTERVAL)


def start() -> dict:
    global _thread
    with _lock:
        if _thread is not None and _thread.is_alive():
            return {"status": "already_running"}
        _stop_event.clear()
        _thread = threading.Thread(target=_polling_loop, daemon=True)
        _thread.start()
        return {"status": "started"}


def stop() -> dict:
    global _thread
    with _lock:
        if _thread is None or not _thread.is_alive():
            return {"status": "not_running"}
    _stop_event.set()
    _thread.join(timeout=5)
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
