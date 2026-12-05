from pymongo import MongoClient
from pymongo.errors import PyMongoError
from pymongo.write_concern import WriteConcern

from config import Config

READ_TIMEOUT = 8

try:
    client = MongoClient(Config.MONGO_URI, tz_aware=True, serverSelectionTimeoutMS=5000, connectTimeoutMS=5000)
except PyMongoError:
    raise RuntimeError('Check MONGO_URI and MongoDB DNS connectivity.') from None

db = client[Config.MONGO_DB_NAME]

users_collection = db['users']
tasks_collection = db['tasks']
live_tasks_cache = db['live_tasks_cache']
keywords_collection = db['keywords']
credit_transactions = db['credit_transactions']
auth_sessions = db['auth_sessions'].with_options(write_concern=WriteConcern('majority'))


def run_transaction(callback):
    with client.start_session() as session:
        return session.with_transaction(callback, write_concern=WriteConcern('majority'))
