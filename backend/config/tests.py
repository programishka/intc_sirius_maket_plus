from unittest.mock import patch

from django.db import OperationalError
from django.test import SimpleTestCase, override_settings


class HealthTests(SimpleTestCase):
    @patch("config.views.connection")
    def test_checks_database(self, database):
        response = self.client.get("/api/health/")
        database.cursor.return_value.__enter__.return_value.execute.assert_called_once_with("SELECT 1")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})

    @patch("config.views.connection")
    def test_database_unavailable(self, database):
        database.cursor.side_effect = OperationalError
        response = self.client.get("/api/health/")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {"status": "unavailable"})


@override_settings(CORS_ALLOWED_ORIGINS=["http://localhost:3000"])
class CorsTests(SimpleTestCase):
    @patch("config.views.connection")
    def test_origins_on_preflight_and_actual_response(self, database):
        for origin, allowed in [
            ("http://localhost:3000", True),
            ("http://localhost:3010", False),
        ]:
            with self.subTest(origin=origin):
                preflight = self.client.options(
                    "/api/health/",
                    headers={"Origin": origin, "Access-Control-Request-Method": "GET"},
                )
                response = self.client.get("/api/health/", headers={"Origin": origin})
                for reply in (preflight, response):
                    self.assertEqual(reply.headers.get("Access-Control-Allow-Origin"), origin if allowed else None)
                if allowed:
                    self.assertIn("GET", preflight.headers["Access-Control-Allow-Methods"])
