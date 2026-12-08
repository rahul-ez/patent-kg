"""Startup distinguishes an offline database from bad credentials/schema safely."""
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import MagicMock, patch

from sqlalchemy.exc import OperationalError, ProgrammingError

path = Path(__file__).resolve().parents[1] / "scripts/database/check_account_storage.py"
spec = importlib.util.spec_from_file_location("check_account_storage", path)
readiness = importlib.util.module_from_spec(spec)
spec.loader.exec_module(readiness)


class StartupReadinessTests(unittest.TestCase):
    def status(self, url="mysql+pymysql://user:private-password@127.0.0.1:3307/patents", failure=None):
        engine = MagicMock()
        if failure:
            engine.connect.side_effect = failure
        with patch.object(readiness, "database_url", return_value=url), patch.object(readiness, "get_engine", return_value=engine):
            status = readiness.account_storage_status()
        return status, engine

    def test_ready_checks_account_columns_without_reading_user_records(self):
        status, engine = self.status()
        self.assertTrue(status["ready"])
        self.assertTrue(status["uses_compose_mysql"])
        calls = engine.connect.return_value.__enter__.return_value.execute.call_args_list
        self.assertEqual(len(calls), 3)
        self.assertTrue(all("LIMIT 0" in str(call.args[0]) for call in calls))

    def test_only_local_compose_port_is_managed(self):
        for url in ["mysql+pymysql://u:p@db.example:3307/patents", "mysql+pymysql://u:p@127.0.0.1:3306/patents"]:
            status, _ = self.status(url=url)
            self.assertFalse(status["uses_compose_mysql"])

    def test_refused_connection_can_trigger_compose_start_without_leaking_details(self):
        failure = OperationalError("private SQL", {}, Exception(2003, "private-password"))
        status, _ = self.status(failure=failure)
        self.assertEqual(status["state"], "unreachable")
        self.assertNotIn("private-password", str(status))

    def test_credentials_and_schema_failures_are_not_treated_as_stopped_docker(self):
        for code, state in [(1045, "credentials"), (1049, "schema"), (1054, "schema"), (1146, "schema")]:
            status, _ = self.status(failure=ProgrammingError("private SQL", {}, Exception(code, "private-password")))
            self.assertFalse(status["ready"])
            self.assertEqual(status["state"], state)
            self.assertNotIn("private-password", str(status))

    def test_missing_credentials_have_configuration_guidance(self):
        with patch.object(readiness, "database_url", side_effect=readiness.DatabaseUnavailable("sensitive details")):
            status = readiness.account_storage_status()
        self.assertEqual(status["state"], "configuration")
        self.assertNotIn("sensitive details", str(status))


if __name__ == "__main__":
    unittest.main()
