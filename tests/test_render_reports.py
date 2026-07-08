import tempfile
import unittest
from pathlib import Path

from scripts.render_html import render_reports


class RenderReportsTest(unittest.TestCase):
    def test_render_report_files(self):
        repo = {
            "period": "daily",
            "rank": 1,
            "full_name": "owner/repo",
            "html_url": "https://github.com/owner/repo",
            "language": "Python",
            "stargazers_count": 10,
            "forks_count": 2,
            "updated_at": "2026-05-20T00:00:00Z",
            "description": "Demo",
            "topics": ["agent"],
            "license": None,
            "confidence": "low",
            "confidence_score": 50,
            "technical_keyword": "Coding Agent Runtime",
            "business_scenario_keyword": "工具调用编排",
            "matched_directions": ["agent 训练框架"],
            "technical_core_summary": "技术摘要第一句。技术摘要第二句。",
            "lab_takeaway": "参考意义。",
            "canonical_period": "daily",
            "canonical_period_label": "今日",
            "periods": ["daily"],
            "ranks_by_period": {"daily": 1},
            "best_rank": 1,
            "risk_notice": "—",
            "risk_severity": None,
            "relevance_level": "medium",
            "relevance_level_label": "可观察",
            "confidence_level": "medium",
            "confidence_level_label": "证据一般",
            "contributors_ai_agents": {
                "human_contributor_count": 2,
                "human_contributor_label": "2",
                "top_contributors": [{"login": "alice"}],
                "ai_code_agents": ["Codex"],
                "human_display": "Top贡献者：alice",
                "ai_agents_display": "AI Agents：Codex",
            },
            "relevance_score": 50,
            "relevance": {
                "score": 50,
                "level": "medium",
                "top_directions": ["agent 训练框架"],
                "focus_matches": ["agent 训练框架"],
                "direction_scores": {},
                "risk": {"keywords": [], "penalty": 0, "notice": "—"},
            },
        }

        with tempfile.TemporaryDirectory() as tmp:
            output_dir = Path(tmp)
            paths = render_reports(
                {"daily": [repo], "weekly": [], "monthly": []},
                output_dir=output_dir,
                template_dir=Path(__file__).resolve().parents[1] / "templates",
                history_dir=output_dir / "history",
            )

            self.assertTrue(paths["html"].exists())
            self.assertTrue(paths["markdown"].exists())
            self.assertTrue(paths["json"].exists())
            self.assertTrue(paths["history"].exists())
            html = paths["html"].read_text(encoding="utf-8")
            self.assertIn("AI Lab Daily Radar", html)
            self.assertIn("按 AI Lab 方向相关性与工程复用性筛选", html)
            self.assertIn("GitHub收藏数", html)
            self.assertIn("仓库复用数", html)
            self.assertIn("★ 10", html)
            self.assertIn("Fork 2", html)
            self.assertIn("language-tag lang-python", html)
            self.assertNotIn("<th>相关性</th>", html)
            self.assertNotIn("<th>可信度</th>", html)
            self.assertNotIn("<th>命中方向</th>", html)
            self.assertNotIn("<h2>跨榜单稳定性分析</h2>", html)
            self.assertNotIn("50/100", html)
            self.assertLess(html.index("AI Lab 重点雷达矩阵"), html.index("三榜单总览"))
            self.assertNotIn("<th>Contributors / AI Code Agents</th>", html)
            self.assertNotIn("<th>风险提示</th>", html)
            self.assertNotIn("<h2>风险提醒</h2>", html)


if __name__ == "__main__":
    unittest.main()
