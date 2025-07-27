import traceback
from pydantic import ValidationError


def handle_exceptions(func):
    def wrapper(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except ValidationError as e:
            print(f'\n{e}')
            if (args[0].__class__.__name__ == 'RecentFilingEntry'):
                print(f'DATA URL: {args[0].data_url}')
            return
        except AttributeError as e:
            print(f'\nAttribute Error: {e}')
            return
        except Exception as e: 
            print(traceback.format_exc())
            if (args[0].__class__.__name__ == 'RecentFilingEntry'):
                print(f'DATA URL: {args[0].data_url}\n')
            return

    return wrapper