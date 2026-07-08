import unittest

from scripts.radar_report import build_unique_matrix_repos


class MatrixFilteringTest(unittest.TestCase):
    def test_includes_top_six_relevance_and_top_two_rank_then_sorts_by_report_order(self):
        groups = {
            "daily": [
                {"full_name": "a/top-one", "rank": 1, "relevance_score": 20, "period": "daily"},
                {"full_name": "a/top-two", "rank": 2, "relevance_score": 15, "period": "daily"},
                {"full_name": "a/high", "rank": 8, "relevance_score": 82, "period": "daily"},
                {"full_name": "a/low-three", "rank": 3, "relevance_score": 10, "period": "daily"},
            ],
            "weekly": [
                {"full_name": "b/high-one", "rank": 9, "relevance_score": 99, "period": "weekly"},
                {"full_name": "b/high-two", "rank": 8, "relevance_score": 95, "period": "weekly"},
                {"full_name": "b/top-one", "rank": 1, "relevance_score": 30, "period": "weekly"},
                {"full_name": "b/top-two", "rank": 2, "relevance_score": 25, "period": "weekly"},
            ],
            "monthly": [
                {"full_name": "c/high-one", "rank": 7, "relevance_score": 94, "period": "monthly"},
                {"full_name": "c/high-two", "rank": 8, "relevance_score": 93, "period": "monthly"},
                {"full_name": "c/high-three", "rank": 9, "relevance_score": 92, "period": "monthly"},
                {"full_name": "c/top-one", "rank": 1, "relevance_score": 10, "period": "monthly"},
                {"full_name": "c/top-two", "rank": 2, "relevance_score": 9, "period": "monthly"},
                {"full_name": "c/low-three", "rank": 3, "relevance_score": 8, "period": "monthly"},
            ],
        }

        rows = build_unique_matrix_repos(groups)
        names = [row["full_name"] for row in rows]

        self.assertEqual(
            names,
            [
                "a/high",
                "a/top-one",
                "a/top-two",
                "b/high-one",
                "b/high-two",
                "b/top-one",
                "b/top-two",
                "c/high-one",
                "c/high-two",
                "c/high-three",
                "c/top-one",
                "c/top-two",
            ],
        )
        self.assertNotIn("a/low-three", names)
        self.assertNotIn("c/low-three", names)

    def test_unique_matrix_merges_duplicate_periods_and_sorts_by_report_order(self):
        groups = {
            "daily": [
                {"full_name": "a/same", "rank": 5, "relevance_score": 90, "confidence_score": 60, "period": "daily", "matched_directions": ["A"]},
                {"full_name": "b/single", "rank": 1, "relevance_score": 90, "confidence_score": 80, "period": "daily", "matched_directions": ["B"]},
            ],
            "weekly": [
                {"full_name": "a/same", "rank": 1, "relevance_score": 70, "confidence_score": 90, "period": "weekly", "matched_directions": ["C"]},
                {"full_name": "c/high", "rank": 9, "relevance_score": 95, "confidence_score": 50, "period": "weekly"},
            ],
        }

        rows = build_unique_matrix_repos(groups)

        self.assertEqual([row["full_name"] for row in rows[:3]], ["b/single", "a/same", "c/high"])
        same = rows[1]
        self.assertEqual(same["periods"], ["daily", "weekly"])
        self.assertEqual(same["canonical_period"], "daily")
        self.assertEqual(same["canonical_period_label"], "今日")
        self.assertEqual(same["relevance_score"], 90)
        self.assertEqual(same["confidence_score"], 90)
        self.assertEqual(same["best_rank"], 1)
        self.assertEqual(same["matched_directions"], ["A", "C"])

    def test_report_order_uses_canonical_period_relevance_then_canonical_rank(self):
        groups = {
            "daily": [
                {"full_name": "daily/lower-rank", "rank": 1, "relevance_score": 80, "confidence_score": 20, "period": "daily"},
                {"full_name": "daily/higher-relevance", "rank": 8, "relevance_score": 90, "confidence_score": 10, "period": "daily"},
            ],
            "weekly": [
                {"full_name": "weekly/highest", "rank": 1, "relevance_score": 99, "confidence_score": 90, "period": "weekly"},
                {"full_name": "cross/appears-weekly", "rank": 1, "relevance_score": 40, "confidence_score": 95, "period": "weekly"},
            ],
            "monthly": [
                {"full_name": "cross/appears-weekly", "rank": 1, "relevance_score": 95, "confidence_score": 60, "period": "monthly"},
                {"full_name": "monthly/high", "rank": 1, "relevance_score": 94, "confidence_score": 60, "period": "monthly"},
            ],
        }

        rows = build_unique_matrix_repos(groups)

        self.assertEqual(
            [row["full_name"] for row in rows],
            [
                "daily/higher-relevance",
                "daily/lower-rank",
                "weekly/highest",
                "cross/appears-weekly",
                "monthly/high",
            ],
        )
        cross = rows[3]
        self.assertEqual(cross["canonical_period"], "weekly")
        self.assertEqual(cross["rank"], 1)


if __name__ == "__main__":
    unittest.main()
