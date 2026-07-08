import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts.render_images import _repo_stats_text, render_summary_png


class RenderImagesTest(unittest.TestCase):
    def test_png_uses_top_six_unique_matrix_repos_and_github_stats(self):
        matrix = [
            {
                "full_name": f"owner/repo-{index}",
                "relevance_score": 95 if index == 6 else 80,
                "stargazers_count": 74231 if index == 1 else None,
                "forks_count": 10590 if index == 1 else None,
                "png_technical_line": f"技术句子 {index} 展示完整判断，保留可读细节且不使用省略号。",
                "png_business_line": f"业务句子 {index} 说明 AI Lab 试点场景，保持完整表达。",
            }
            for index in range(1, 8)
        ]
        context = {
            "hero_summary": "第一句。第二句。第三句。",
            "matrix_repos": matrix,
            "kpis": [
                {"label": "扫描项目", "value": "7"},
                {"label": "雷达入选", "value": "6"},
                {"label": "高相关", "value": "2"},
                {"label": "风险提示", "value": "0"},
            ],
            "direction_heatmap": [
                {"direction": "Agent 训练框架", "cells": [{"count": 1, "level": 1}, {"count": 2, "level": 2}, {"count": 3, "level": 3}]}
            ],
            "trend_analysis": {"title": "周度动量", "summary": "近 6 天持续出现的关键词包括 Agent，适合继续观察。"},
        }

        text_calls = []

        def capture_text(self, xy, text, *args, **kwargs):
            text_calls.append(str(text))

        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch("PIL.ImageDraw.ImageDraw.text", new=capture_text):
                path = render_summary_png(context, Path(tmp) / "summary.png")
            self.assertTrue(path.exists())

        joined = "\n".join(text_calls)
        self.assertIn("owner/repo-1", joined)
        self.assertIn("owner/repo-6", joined)
        self.assertNotIn("owner/repo-7", joined)
        self.assertIn("技术句子 1 展示完整判断", joined)
        self.assertIn("业务句子 1 说明 AI Lab", joined)
        self.assertIn("产品｜", joined)
        self.assertIn("★ 收藏数", joined)
        self.assertIn("Fork 复用数", joined)
        self.assertIn("★ 74.2k  Fork 10.6k", joined)
        self.assertIn("★ -  Fork -", joined)
        self.assertIn("AI方向热力图", joined)
        self.assertIn("历史分析", joined)
        self.assertIn("Agent 训练", joined)
        self.assertNotIn("关键词热度", joined)
        self.assertNotIn("…", joined)
        self.assertNotIn("★★★", joined)
        self.assertNotIn("★★☆", joined)
        self.assertNotIn("证据一般", joined)
        self.assertNotIn("confidence", joined.lower())
        self.assertEqual(_repo_stats_text({"stargazers_count": 1200000, "forks_count": 999}), "★ 1.2m  Fork 999")
        self.assertEqual(_repo_stats_text({}), "★ -  Fork -")

    def test_missing_logo_does_not_crash_png_generation(self):
        context = {
            "hero_summary": "第一句。第二句。",
            "matrix_repos": [
                {
                    "full_name": f"owner/repo-{index}",
                    "relevance_score": 80,
                    "png_technical_line": "短技术句。",
                    "png_business_line": "短场景句。",
                }
                for index in range(1, 7)
            ],
            "kpis": [],
            "direction_heatmap": [],
        }

        with tempfile.TemporaryDirectory() as tmp:
            missing_logo = Path(tmp) / "missing-logo.png"
            with mock.patch("scripts.render_images.LOGO_PATH", missing_logo):
                path = render_summary_png(context, Path(tmp) / "summary.png")
            self.assertTrue(path.exists())


if __name__ == "__main__":
    unittest.main()
