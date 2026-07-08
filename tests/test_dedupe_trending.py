import unittest
from unittest import mock

from scripts.radar_report import dedupe_trending_repos


class DedupeTrendingTest(unittest.TestCase):
    def test_canonical_period_priority_and_unique_fetch_input(self):
        groups = {
            "daily": [{"full_name": "owner/repo", "rank": 3}, {"full_name": "owner/daily", "rank": 1}],
            "weekly": [{"full_name": "owner/repo", "rank": 1}],
            "monthly": [{"full_name": "owner/repo", "rank": 2}, {"full_name": "owner/monthly", "rank": 1}],
        }

        annotated, unique_repos = dedupe_trending_repos(groups)

        by_name = {repo["full_name"]: repo for repo in unique_repos}
        self.assertEqual(len(unique_repos), 3)
        self.assertEqual(by_name["owner/repo"]["canonical_period"], "daily")
        self.assertEqual(by_name["owner/repo"]["canonical_period_label"], "今日")
        self.assertEqual(by_name["owner/repo"]["periods"], ["daily", "weekly", "monthly"])
        self.assertEqual(by_name["owner/repo"]["ranks_by_period"], {"daily": 3, "weekly": 1, "monthly": 2})
        self.assertEqual(by_name["owner/repo"]["best_rank"], 1)
        self.assertEqual(annotated["weekly"][0]["canonical_period"], "daily")

        fetch = mock.Mock()
        for repo in unique_repos:
            fetch(repo)
        self.assertEqual(fetch.call_count, 3)
        self.assertEqual([call.args[0]["full_name"] for call in fetch.call_args_list].count("owner/repo"), 1)


if __name__ == "__main__":
    unittest.main()
