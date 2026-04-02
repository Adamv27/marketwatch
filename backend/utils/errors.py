import traceback
from functools import wraps
from pydantic import ValidationError
from flask import jsonify
import logging

_log = logging.getLogger(__name__)


def handle_exceptions(func):
    @wraps(func)
    def wrapper(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except ValidationError as e:
            _log.error(f'\n{e}')
            if args and args[0].__class__.__name__ == 'RecentFilingEntry':
                _log.error(f'DATA URL: {args[0].data_url}')
            return jsonify({'error': 'Validation error', 'detail': str(e)}), 500
        except AttributeError as e:
            _log.error(f'\nAttribute Error: {e}')
            return jsonify({'error': 'Attribute error', 'detail': str(e)}), 500
        except Exception as e:
            _log.error(traceback.format_exc())
            if args and args[0].__class__.__name__ == 'RecentFilingEntry':
                _log.error(f'DATA URL: {args[0].data_url}\n')
            return jsonify({'error': 'Internal server error', 'detail': str(e)}), 500

    return wrapper