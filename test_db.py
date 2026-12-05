from pymongo import MongoClient
from pymongo.errors import PyMongoError


def main() -> None:
    from config import Config

    try:
        with MongoClient(Config.MONGO_URI, serverSelectionTimeoutMS=5000) as client:
            topology = client.admin.command('hello')
            client.admin.command('ping')

            wire_version = topology.get('maxWireVersion', 0)
            transactions_supported = topology.get('logicalSessionTimeoutMinutes') is not None and (
                (bool(topology.get('setName')) and wire_version >= 7)
                or (topology.get('msg') == 'isdbgrid' and wire_version >= 8)
            )
            if not transactions_supported:
                raise SystemExit('MongoDB is reachable, but its topology does not support transactions.')

            print('MongoDB is reachable and its topology supports transactions.')
            print(client[Config.MONGO_DB_NAME].list_collection_names())
    except PyMongoError as error:
        raise SystemExit(f'MongoDB connection check failed ({type(error).__name__}).') from None


if __name__ == "__main__":
    main()
