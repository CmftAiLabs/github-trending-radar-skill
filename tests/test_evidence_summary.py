import unittest
from unittest import mock

from scripts.summarize_repo import polish_evidence, summarize_repo


class EvidenceSummaryTest(unittest.TestCase):
    def test_summary_uses_readme_evidence_not_template(self):
        repo = {
            "full_name": "owner/codegraph",
            "description": "A code graph tool",
            "topics": ["code-graph"],
            "readme": (
                "# CodeGraph\n"
                "The architecture builds a code graph from repository symbols and dependency edges. "
                "A CLI exports the graph through an API for local analysis."
            ),
            "rank": 1,
            "period": "daily",
            "stargazers_count": 10,
            "fallback_signals": {
                "root_files": ["pyproject.toml"],
                "manifests": {"pyproject.toml": ""},
                "contributors_count": None,
                "contributors_partial": True,
                "top_contributors": [],
            },
        }

        result = summarize_repo(repo)

        self.assertIn("architecture builds a code graph", result["technical_core_summary"])
        self.assertNotIn("项目围绕", result["technical_core_summary"])
        self.assertNotIn("当前可见工程证据", result["technical_core_summary"])

    def test_polish_fallback_returns_original(self):
        with mock.patch("scripts.summarize_repo._polish_with_provider", side_effect=RuntimeError("boom")):
            result = polish_evidence("Original README evidence.", {"enabled": True, "provider": "future"})

        self.assertEqual(result, "Original README evidence.")

    def test_contributor_display_api_partial_does_not_show_zero(self):
        repo = {
            "full_name": "owner/partial",
            "description": "agent framework with tool calling",
            "topics": ["agent"],
            "readme": "The agent framework provides tool calling and an API.",
            "rank": 1,
            "period": "daily",
            "stargazers_count": 0,
            "fallback_signals": {
                "contributors_count": None,
                "contributors_partial": True,
                "top_contributors": [],
            },
        }

        result = summarize_repo(repo)

        self.assertEqual(result["contributors_ai_agents"]["human_display"], "Top贡献者：未知 / API partial")
        self.assertNotIn("0", result["contributors_ai_agents"]["human_display"])

    def test_contributor_display_shows_top_three_names(self):
        repo = {
            "full_name": "owner/contributors",
            "description": "agent framework with tool calling",
            "topics": ["agent"],
            "readme": "The agent framework provides tool calling and an API.",
            "rank": 1,
            "period": "daily",
            "stargazers_count": 0,
            "fallback_signals": {
                "contributors_count": 4,
                "contributors_partial": False,
                "top_contributors": [
                    {"login": "alice"},
                    {"login": "bob"},
                    {"login": "carol"},
                    {"login": "dave"},
                ],
            },
        }

        result = summarize_repo(repo)

        self.assertEqual(result["contributors_ai_agents"]["human_display"], "Top贡献者：alice、bob、carol")
        self.assertNotIn("dave", result["contributors_ai_agents"]["human_display"])
        self.assertNotIn("等 4 人", result["contributors_ai_agents"]["human_display"])


if __name__ == "__main__":
    unittest.main()
