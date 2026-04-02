import os
import logging


def setup_logging():
    root_logger = logging.getLogger() 
    numeric_level = getattr(logging, os.getenv('LOG_LEVEL', default='INFO').upper())
    root_logger.setLevel(numeric_level)

    console_handler = logging.StreamHandler()
    console_handler.setLevel(numeric_level)
    console_handler.setFormatter(logging.Formatter('[%(asctime)s] %(levelname)s: %(message)s'))
    root_logger.addHandler(console_handler)

    os.makedirs('logs', exist_ok=True)

    file_handler = logging.FileHandler('logs/app.log')
    file_handler.setLevel(logging.ERROR)
    file_handler.setFormatter(logging.Formatter('[%(asctime)s] %(levelname)s: %(message)s'))
    root_logger.addHandler(file_handler)