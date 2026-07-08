import unittest

import requests

from scripts.fetch_repo_details import GitHubClient


class GitHubClientRetryTest(unittest.TestCase):
    def test_uses_session_and_retry_adapter(self):
        client = GitHubClient(token=None, timeout_seconds=6)

        self.assertIsInstance(client.session, requests.Session)
        adapter = client.session.get_adapter("https://api.github.com")
        retry = adapter.max_retries

        self.assertEqual(retry.total, 3)
        self.assertEqual(retry.connect, 3)
        self.assertEqual(retry.read, 3)
        self.assertEqual(retry.backoff_factor, 1)
        self.assertIn(429, retry.status_forcelist)
        self.assertIn("GET", retry.allowed_methods)


if __name__ == "__main__":
    unittest.main()
