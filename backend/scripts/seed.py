"""Wipe and re-insert the demo data.  Run: python -m scripts.seed"""

from decimal import Decimal
from datetime import date

import bcrypt
from pymongo import MongoClient

from app.config import settings
from app.tools.common import to_mongo_date, to_paise
from scripts.mock_data import INSTITUTES, build_data


def to_document(row: dict) -> dict:
    """Plain Python row -> MongoDB document."""
    document = {}
    for key, value in row.items():
        if isinstance(value, Decimal):
            value = to_paise(value)
        elif isinstance(value, date):
            value = to_mongo_date(value)
        document["_id" if key == "id" else key] = value
    return document


def seed(db, password: str) -> dict:
    data = build_data()
    password_hash = bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()
    data["institutes"] = [{k: i[k] for k in ("id", "name", "city")} for i in INSTITUTES]
    data["users"] = [{"id": i["id"], "institute_id": i["id"], "email": i["email"],
                      "name": i["owner"], "password_hash": password_hash} for i in INSTITUTES]

    for name, rows in data.items():
        db[name].drop()
        db[name].insert_many([to_document(row) for row in rows])

    db["users"].create_index("email", unique=True)
    db["students"].create_index([("institute_id", 1), ("roll_no", 1)], unique=True)
    db["fees"].create_index([("student_id", 1), ("month", 1)], unique=True)
    db["fees"].create_index([("institute_id", 1), ("month", 1)])
    db["payments"].create_index([("institute_id", 1), ("paid_on", 1)])
    db["attendance"].create_index([("student_id", 1), ("day", 1)], unique=True)
    db["attendance"].create_index([("institute_id", 1), ("day", 1)])
    return {name: len(rows) for name, rows in data.items()}


def main():
    client = MongoClient(settings.mongo_admin_uri, serverSelectionTimeoutMS=5000)
    counts = seed(client[settings.mongo_db], settings.demo_password)
    print("Seeded: " + ", ".join(f"{n} {name}" for name, n in counts.items()))
    for institute in INSTITUTES:
        print(f"  login: {institute['email']}  (password from DEMO_PASSWORD)")


if __name__ == "__main__":
    main()
