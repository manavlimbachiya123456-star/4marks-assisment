import os

import pytest
from pymongo import MongoClient
from pymongo.errors import OperationFailure

from app.config import settings
from app.db import TenantDB

COLLECTIONS = ["users", "batches", "students", "fees", "payments", "attendance"]


@pytest.mark.parametrize("name", COLLECTIONS)
def test_only_own_documents_are_returned(name):
    assert {d["institute_id"] for d in TenantDB(1).find(name)} == {1}


@pytest.mark.parametrize("query", [
    {"institute_id": 2},
    {"$or": [{"institute_id": 2}, {"institute_id": {"$exists": True}}]},
])
def test_a_filter_cannot_widen_the_tenant(query):
    assert all(d["institute_id"] == 1 for d in TenantDB(1).find("students", query))


def test_unknown_collection_is_rejected():
    with pytest.raises(ValueError):
        TenantDB(1).find("system.users")


def test_tenant_db_has_no_write_methods():
    public = [name for name in dir(TenantDB(1)) if not name.startswith("_")]
    assert sorted(public) == ["find", "institute_id"]


def test_relationships_stay_inside_one_institute():
    """MongoDB has no foreign keys, so check the seeded data."""
    for institute in (1, 2):
        db = TenantDB(institute)
        ids = {name: {d["_id"] for d in db.find(name)} for name in ("batches", "students", "fees")}
        assert all(s["batch_id"] in ids["batches"] for s in db.find("students"))
        assert all(f["student_id"] in ids["students"] for f in db.find("fees"))
        assert all(p["fee_id"] in ids["fees"] for p in db.find("payments"))
        assert all(a["student_id"] in ids["students"] for a in db.find("attendance"))


@pytest.mark.skipif(not os.getenv("TEST_READONLY_URI"), reason="needs a real read-only MongoDB user")
def test_app_user_cannot_write():
    client = MongoClient(os.environ["TEST_READONLY_URI"])
    with pytest.raises(OperationFailure) as error:
        client[settings.mongo_db]["write_check"].insert_one({"x": 1})
    assert error.value.code in (13, 8000)  # not authorised (8000 is Atlas)
