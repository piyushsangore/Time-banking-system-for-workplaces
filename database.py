from pymongo import MongoClient
from pymongo.errors import PyMongoError
from pymongo.write_concern import WriteConcern

from config import Config

try:
    client = MongoClient(Config.MONGO_URI, tz_aware=True)
except PyMongoError:
    raise RuntimeError('Check MONGO_URI and MongoDB DNS connectivity.') from None

db = client[Config.MONGO_DB_NAME]

users_collection = db['users']
tasks_collection = db['tasks']
credit_transactions = db['credit_transactions']


def run_transaction(callback):
    with client.start_session() as session:
        return session.with_transaction(callback, write_concern=WriteConcern('majority'))
