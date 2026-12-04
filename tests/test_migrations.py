"""Schema migrations: a database written by an older version opens, upgrades and keeps its data."""

import sqlite3
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from jsa import store as store_module
from jsa.config import ConfigError
from jsa.models import Job
from jsa.store import SCHEMA, Store

V2 = [(2, "a column and an index, as a real migration would add",
       ["ALTER TABLE applications ADD COLUMN salary_note TEXT",
        "CREATE INDEX applications_next_action ON applications(next_action_at)"])]
BROKEN = [(2, "fails half way", ["ALTER TABLE applications ADD COLUMN salary_note TEXT",
                                 "CREATE INDEX nope ON no_such_table(x)"])]


def legacy_v1(path: Path) -> None:
    """A database exactly as releases up to 1.2 wrote it: version in meta, user_version 0."""
    db = sqlite3.connect(path)
    db.executescript(SCHEMA)
    db.execute("INSERT INTO meta(key, value) VALUES ('schema_version', '1')")
    db.execute("INSERT INTO jobs(id, source, company, title, url, first_seen, last_seen) "
               "VALUES ('j1', 'greenhouse', 'Acme', 'HR Advisor', 'https://example.com/1', '2026-01-01', '2026-01-02')")
    db.execute("INSERT INTO applications(job_id, status, created_at, last_update) "
               "VALUES ('j1', 'submitted', '2026-01-03', '2026-01-03')")
    db.commit()
    db.close()


def user_version(path: Path) -> int:
    db = sqlite3.connect(path)
    try:
        return db.execute("PRAGMA user_version").fetchone()[0]
    finally:
        db.close()


class MigrationCase(unittest.TestCase):
    def setUp(self):
        self._tmp = TemporaryDirectory()
        self.path = Path(self._tmp.name) / "jobs.db"

    def tearDown(self):
        self._tmp.cleanup()

    def test_a_new_database_starts_at_the_current_version(self):
        with Store(self.path) as s:
            self.assertEqual(s.version(), store_module.SCHEMA_VERSION)
            self.assertEqual(s.get_meta("schema_version"), str(store_module.SCHEMA_VERSION))
        self.assertEqual(user_version(self.path), store_module.SCHEMA_VERSION)

    def test_a_v1_database_is_adopted_without_changes(self):
        legacy_v1(self.path)
        with Store(self.path) as s:
            self.assertEqual(s.version(), 1)
            self.assertEqual(s.application("j1")["status"], "submitted")
        self.assertEqual(user_version(self.path), 1)

    def test_a_v1_database_upgrades_keeps_its_data_and_leaves_a_backup(self):
        legacy_v1(self.path)
        with mock.patch.object(store_module, "MIGRATIONS", V2):
            with Store(self.path) as s:
                self.assertEqual(s.version(), 2)
                self.assertEqual(s.get_meta("schema_version"), "2")
                self.assertEqual(s.application("j1")["status"], "submitted")
                cols = {r[1] for r in s.db.execute("PRAGMA table_info(applications)")}
                self.assertIn("salary_note", cols)
                s.upsert_job(Job(source="greenhouse", company="Beta", title="HRBP", url="https://example.com/2"))
            with Store(self.path) as s:  # reopening applies nothing twice
                self.assertEqual(s.migrate(), [])
        backup = self.path.with_name("jobs.db.before-v2")
        self.assertTrue(backup.exists())
        self.assertEqual(user_version(backup), 1)

    def test_a_failing_migration_leaves_the_database_as_it_was(self):
        legacy_v1(self.path)
        with mock.patch.object(store_module, "MIGRATIONS", BROKEN):
            with self.assertRaises(sqlite3.OperationalError):
                Store(self.path)
        with Store(self.path) as s:
            self.assertEqual(s.version(), 1)
            cols = {r[1] for r in s.db.execute("PRAGMA table_info(applications)")}
            self.assertNotIn("salary_note", cols)

    def test_a_database_from_a_newer_release_is_refused_untouched(self):
        legacy_v1(self.path)
        db = sqlite3.connect(self.path)
        db.execute("PRAGMA user_version = 99")
        db.commit()
        db.close()
        with self.assertRaises(ConfigError) as caught:
            Store(self.path)
        self.assertIn("newer", caught.exception.problem)
        self.assertEqual(user_version(self.path), 99)

    def test_migrations_are_numbered_in_order_after_the_base(self):
        versions = [v for v, _, _ in store_module.MIGRATIONS]
        self.assertEqual(versions, list(range(store_module.BASE_VERSION + 1, store_module.BASE_VERSION + 1 + len(versions))))
