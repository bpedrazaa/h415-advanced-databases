"""Tests of the pre-load DBLP count probe, without a database."""

import psycopg

from bench import dataset


def test_postgres_missing_database_is_empty(monkeypatch):
    monkeypatch.setattr(dataset, "postgres_database_exists", lambda name: False)
    monkeypatch.setattr(dataset, "make_target", lambda database, name: pytest_fail())
    assert dataset.count("postgres", "dblp_sample") == 0


def test_postgres_missing_table_is_empty(monkeypatch):
    target = FakeTarget()
    monkeypatch.setattr(dataset, "postgres_database_exists", lambda name: True)
    monkeypatch.setattr(dataset, "make_target", lambda database, name: target)
    assert dataset.count("postgres", "dblp") == 0
    assert target.conn.closed


def test_postgres_count_subtracts_write_leftovers(monkeypatch):
    target = FakeCountTarget()
    monkeypatch.setattr(dataset, "postgres_database_exists", lambda name: True)
    monkeypatch.setattr(dataset, "make_target", lambda database, name: target)
    monkeypatch.setattr(dataset, "document_count", lambda target: 10)
    assert dataset.count("postgres", "dblp") == 7
    assert target.conn.closed


def pytest_fail():
    raise AssertionError("the target must not be opened when the database is missing")


class FakeTarget:
    name = "postgres"
    table = "publications"

    def __init__(self):
        self.conn = FakeConnection()


class FakeConnection:
    closed = False

    def execute(self, *args):
        raise psycopg.errors.UndefinedTable("relation publications does not exist")

    def close(self):
        self.closed = True


class FakeCountTarget:
    name = "postgres"
    table = "publications"

    def __init__(self):
        self.conn = FakeCountConnection()


class FakeCountConnection:
    closed = False

    def execute(self, *args):
        return self

    def fetchone(self):
        return (3,)

    def close(self):
        self.closed = True
