import os
from dotenv import load_dotenv

load_dotenv()


def required_env(name: str) -> str:
    value = os.getenv(name, '').strip()
    if not value:
        raise RuntimeError(f'{name} is required. Set it in the environment or .env.')
    return value


class Config:
    SECRET_KEY = required_env('SECRET_KEY')
    MONGO_URI = required_env('MONGO_URI')
    MONGO_DB_NAME = os.getenv('MONGO_DB_NAME', 'timebank')
    DEBUG = os.getenv('FLASK_DEBUG', '0').strip().lower() in {'1', 'true', 'yes', 'on'}
    SESSION_COOKIE_SECURE = os.getenv('SESSION_COOKIE_SECURE', '0').strip().lower() in {'1', 'true', 'yes', 'on'}
    TIMEBANK_TIMING = os.getenv('TIMEBANK_TIMING', '0') == '1'
