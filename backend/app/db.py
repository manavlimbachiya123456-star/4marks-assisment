"""MongoDB access for the running app.

All reads go through TenantDB, which always adds the logged-in institute_id to
the filter. It has no write methods at all.
"""

from pymongo import MongoClient

from app.config import settings

COLLECTIONS = {"institutes", "users", "batches", "students", "fees", "payments", "attendance"}

# connect=False: do not contact the server until the first query
client = MongoClient(settings.mongo_app_uri, connect=False, serverSelectionTimeoutMS=5000)


def database():
    return client[settings.mongo_db]


class TenantDB:
    def __init__(self, institute_id: int):
        self.institute_id = int(institute_id)

    def find(self, collection: str, query: dict | None = None) -> list[dict]:
        if collection not in COLLECTIONS:
            raise ValueError(f"Unknown collection: {collection}")
        # $and means a filter passed in can narrow the result but never widen it
        field = "_id" if collection == "institutes" else "institute_id"
        safe_query = {"$and": [query or {}, {field: self.institute_id}]}
        cursor = database()[collection].find(safe_query).max_time_ms(settings.query_timeout_ms)
        return list(cursor)
