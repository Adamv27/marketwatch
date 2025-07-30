import traceback
from pydantic import ValidationError
import logging

_log = logging.getLogger(__name__)


def handle_exceptions(func):
    def wrapper(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except ValidationError as e:
            _log.error(f'\n{e}')
            if (args[0].__class__.__name__ == 'RecentFilingEntry'):
                _log.error(f'DATA URL: {args[0].data_url}')
            return
        except AttributeError as e:
            _log.error(f'\nAttribute Error: {e}')
            return
        except Exception as e: 
            _log.error(traceback.format_exc())
            if (args[0].__class__.__name__ == 'RecentFilingEntry'):
                _log.error(f'DATA URL: {args[0].data_url}\n')
            return

    return wrapper