from pydantic import ValidationError


def handle_exceptions(func):
    def wrapper(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except ValidationError as e:
            error = e.errors()[0]
            print()
            print(e)
            print()
            return None
        except Exception as e:
            print(f'Error: {e}')
            return None

    return wrapper