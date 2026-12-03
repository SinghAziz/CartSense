"""Health endpoint contract: public, and it proves the perception library imports."""

from django.test import TestCase


class HealthTests(TestCase):
    def test_health_is_public_and_reports_perception(self):
        response = self.client.get("/api/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "ok")
        self.assertEqual(response.json()["perception"], "ok")
