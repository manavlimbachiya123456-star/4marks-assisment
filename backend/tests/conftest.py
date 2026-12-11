"""Tests use an in-memory fake (mongomock) by default.

To run them against a real server, set TEST_MONGO_URI to a user that can write.
They only touch the database "eduquery_test", never your real one.
"""

import os

import mongomock
import pytest
from pymongo import MongoClient

from app import db
from app.config import settings
from evaluation.cases import TODAY
from scripts.seed import seed

TEST_URI = os.getenv("TEST_MONGO_URI")


@pytest.fixture(scope="session")
def test_client():
    client = MongoClient(TEST_URI) if TEST_URI else mongomock.MongoClient()
    seed(client["eduquery_test"], settings.demo_password)
    return client


@pytest.fixture(autouse=True)
def fixed_settings(monkeypatch, test_client):
    """Same data, date and planner for every test, with no paid API calls."""
    monkeypatch.setattr(db, "client", test_client)
    monkeypatch.setattr(settings, "mongo_db", "eduquery_test")
    monkeypatch.setattr(settings, "reference_date", TODAY)
    monkeypatch.setattr(settings, "planner", "offline")
