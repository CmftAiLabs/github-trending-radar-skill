import unittest

from scripts.score_relevance import confidence_level_label, relevance_level_label, score_relevance


class ScoreRelevanceTest(unittest.TestCase):
    def test_scores_top_directions_without_matching_everything(self):
        repo = {
            "full_name": "example/agent-training",
            "description": "Multi-agent agent framework and agent benchmark for developer tools",
            "topics": ["agent", "benchmark", "mcp"],
            "readme": "Agent benchmark training evaluation pipeline with tool calling and agent memory.",
            "confidence_score": 80,
            "stargazers_count": 12000,
            "rank": 1,
            "period": "daily",
            "fallback_signals": {"docs": ["docs/intro.md"], "examples": ["examples/demo.py"], "manifests": {"pyproject.toml": ""}},
        }

        result = score_relevance(repo)

        self.assertGreaterEqual(result["score"], 70)
        self.assertLessEqual(len(result["top_directions"]), 3)
        self.assertIn("Agent 训练框架", result["top_directions"])
        self.assertIn(result["level_label"], {"高相关", "可观察", "低相关"})

    def test_broad_words_do_not_overmatch(self):
        repo = {
            "full_name": "example/broad",
            "description": "developer runtime workflow automation cli",
            "topics": [],
            "readme": "developer runtime workflow automation cli",
            "confidence_score": 80,
            "stargazers_count": 0,
            "rank": 9,
            "period": "monthly",
            "fallback_signals": {},
        }

        result = score_relevance(repo)

        self.assertEqual(result["top_directions"], [])

    def test_risk_penalty_reduces_score(self):
        base = {
            "full_name": "example/security",
            "description": "security privacy sandbox for enterprise workflow",
            "topics": ["security"],
            "readme": "security privacy sandbox",
            "confidence_score": 80,
            "stargazers_count": 0,
            "rank": 4,
            "period": "weekly",
            "fallback_signals": {},
        }
        safe = score_relevance(base)
        risky = score_relevance({**base, "readme": "security privacy sandbox captcha bypass password attack"})

        self.assertLess(risky["score"], safe["score"])
        self.assertIn("captcha bypass", risky["risk"]["keywords"])

    def test_relevance_label_thresholds(self):
        self.assertEqual(relevance_level_label(80), "高相关")
        self.assertEqual(relevance_level_label(79), "可观察")
        self.assertEqual(relevance_level_label(55), "可观察")
        self.assertEqual(relevance_level_label(54), "低相关")

    def test_confidence_label_thresholds(self):
        self.assertEqual(confidence_level_label(80), "证据充分")
        self.assertEqual(confidence_level_label(79), "证据一般")
        self.assertEqual(confidence_level_label(50), "证据一般")
        self.assertEqual(confidence_level_label(49), "证据不足")


if __name__ == "__main__":
    unittest.main()
