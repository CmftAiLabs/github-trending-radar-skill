import unittest
from datetime import datetime, timezone

from scripts.score_confidence import score_confidence


class ScoreConfidenceTest(unittest.TestCase):
    def test_scores_evidence_structure_and_maintenance_not_popularity(self):
        repo = {
            "description": "Agent framework",
            "topics": ["agent"],
            "readme": "# Title\n## Usage\n" + "agent workflow " * 140,
            "license": {"name": "MIT"},
            "updated_at": "2026-05-01T00:00:00Z",
            "stargazers_count": 1_000_000,
            "open_issues_count": 10,
            "fallback_signals": {
                "docs": ["docs/index.md"],
                "examples": ["examples/demo.py"],
                "root_files": ["pyproject.toml", "Dockerfile"],
                "manifests": {"pyproject.toml": ""},
                "tests": ["tests/test_demo.py"],
                "ci": [".github/workflows/test.yml"],
                "docker_files": ["Dockerfile"],
                "source_tree_sample": ["src/app.py"],
                "tags": [{"name": "v1.0.0"}],
                "contributors_count": 3,
            },
        }

        result = score_confidence(repo, now=datetime(2026, 5, 21, tzinfo=timezone.utc))

        self.assertGreaterEqual(result["score"], 80)
        self.assertEqual(result["breakdown"]["engineering_structure"], 35)

    def test_confidence_level_thresholds(self):
        self.assertEqual(score_confidence({"readme": "", "fallback_signals": {}})["level"], "low")
        self.assertEqual(score_confidence({"readme": "x" * 400, "description": "d", "fallback_signals": {"root_files": ["pyproject.toml"]}})["level"], "low")
        self.assertEqual(
            score_confidence(
                {
                    "description": "d",
                    "topics": ["agent"],
                    "readme": "# T\n## Usage\n" + "x" * 1500,
                    "fallback_signals": {
                        "docs": ["docs/index.md"],
                        "root_files": ["pyproject.toml"],
                        "manifests": {"pyproject.toml": ""},
                        "source_tree_sample": ["src/app.py"],
                        "contributors_count": 1,
                    },
                }
            )["level_label"],
            "证据一般",
        )


if __name__ == "__main__":
    unittest.main()
