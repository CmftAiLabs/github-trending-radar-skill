import unittest

from scripts.run_report import should_deep_fetch


class DeepFetchSelectionTest(unittest.TestCase):
    def test_broader_targets(self):
        self.assertTrue(should_deep_fetch({"relevance_score": 60, "rank": 9}))
        self.assertTrue(should_deep_fetch({"relevance_score": 10, "rank": 3}))
        self.assertTrue(should_deep_fetch({"technical_keyword": "Agent Memory", "rank": 9, "relevance_score": 10}))
        self.assertTrue(should_deep_fetch({"business_scenario_keyword": "工具调用编排", "rank": 9, "relevance_score": 10}))
        self.assertFalse(should_deep_fetch({"technical_keyword": "Browser Automation", "rank": 4, "relevance_score": 59}))


if __name__ == "__main__":
    unittest.main()
