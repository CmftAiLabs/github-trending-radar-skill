import unittest
from unittest import mock

import requests

from scripts.fetch_repo_details import fetch_repo_deep_details, fetch_repo_details


class FakeClient403:
    def get_json(self, path_or_url, *, accept="application/vnd.github+json"):
        response = requests.Response()
        response.status_code = 403
        response._content = b'{"message":"API rate limit exceeded"}'
        raise requests.HTTPError(response=response)

    def get_text(self, path_or_url, *, accept="application/vnd.github.raw"):
        response = requests.Response()
        response.status_code = 403
        response._content = b'{"message":"API rate limit exceeded"}'
        raise requests.HTTPError(response=response)


class FakeClientConnectionReset:
    def get_json(self, path_or_url, *, accept="application/vnd.github+json"):
        if path_or_url.endswith("/owner/repo"):
            return {
                "description": "Metadata description",
                "default_branch": "main",
                "html_url": "https://github.com/owner/repo",
                "topics": ["agent"],
            }
        raise requests.ConnectionError("connection reset")

    def get_text(self, path_or_url, *, accept="application/vnd.github.raw"):
        raise requests.ConnectionError("connection reset")


class FetchRepoDetails403Test(unittest.TestCase):
    def test_403_returns_partial_repo_details(self):
        repo = {
            "period": "daily",
            "rank": 1,
            "owner": "owner",
            "name": "repo",
            "full_name": "owner/repo",
            "html_url": "https://github.com/owner/repo",
            "description": "Trending description",
        }

        result = fetch_repo_details(repo, FakeClient403())

        self.assertEqual(result["full_name"], "owner/repo")
        self.assertEqual(result["description"], "Trending description")
        self.assertEqual(result["confidence"], "low")
        self.assertTrue(result["api_errors"])

    def test_connection_error_returns_partial_fallback_signals(self):
        repo = {
            "period": "daily",
            "rank": 1,
            "owner": "owner",
            "name": "repo",
            "full_name": "owner/repo",
            "html_url": "https://github.com/owner/repo",
            "description": "Trending description",
        }

        result = fetch_repo_details(repo, FakeClientConnectionReset())

        self.assertEqual(result["full_name"], "owner/repo")
        self.assertEqual(result["description"], "Metadata description")
        self.assertEqual(result["fallback_signals"]["ci"], [])
        self.assertTrue(result["api_errors"])

    def test_deep_fetch_does_not_overwrite_lightweight_contributors(self):
        repo = {
            "period": "daily",
            "rank": 1,
            "owner": "owner",
            "name": "repo",
            "full_name": "owner/repo",
            "default_branch": "main",
            "fallback_signals": {
                "contributors_count": 3,
                "contributors_partial": False,
                "top_contributors": [{"login": "alice"}, {"login": "bob"}],
                "docs": [],
                "examples": [],
            },
            "api_errors": [],
        }
        deep = {
            "docs": ["docs/index.md"],
            "examples": ["examples/demo.py"],
            "tests": ["tests/test_demo.py"],
            "ci": [".github/workflows/test.yml"],
            "releases": [{"name": "v1"}],
            "tags": [{"name": "v1"}],
            "devcontainer": [".devcontainer/devcontainer.json"],
            "contributors_count": None,
            "contributors_partial": True,
            "top_contributors": [],
        }

        with mock.patch("scripts.fetch_repo_details.fetch_deep_signals", return_value=deep):
            result = fetch_repo_deep_details(repo, FakeClientConnectionReset())

        fallback = result["fallback_signals"]
        self.assertEqual(fallback["contributors_count"], 3)
        self.assertFalse(fallback["contributors_partial"])
        self.assertEqual(fallback["top_contributors"], [{"login": "alice"}, {"login": "bob"}])
        self.assertEqual(fallback["docs"], ["docs/index.md"])
        self.assertEqual(fallback["ci"], [".github/workflows/test.yml"])


if __name__ == "__main__":
    unittest.main()
