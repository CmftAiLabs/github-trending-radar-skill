import unittest

from scripts.extract_keywords import extract_keywords


class ExtractKeywordsTest(unittest.TestCase):
    def test_extracts_keywords_without_topics(self):
        repo = {
            "full_name": "acme/rag-agent",
            "description": "RAG workflow automation for developer teams",
            "topics": [],
            "readme": "# RAG Agent\n## Usage\nUse retrieval and agent workflow for code review.",
            "fallback_signals": {
                "root_files": ["pyproject.toml"],
                "root_dirs": ["docs", "examples"],
                "manifests": {"pyproject.toml": "[project]\nname='rag-agent'"},
            },
            "stargazers_count": 999999,
        }

        result = extract_keywords(repo)

        self.assertIn(result["technical_keyword"], {"Codebase Knowledge Graph", "Workflow Skill Methodology", "Agent-Native CLI", "Developer Runtime"})
        self.assertIn(result["business_scenario_keyword"], {"内部代码库理解", "研发流程标准化", "企业知识库增强"})

    def test_readme_none_does_not_crash(self):
        repo = {
            "full_name": "owner/no-readme",
            "description": "CLI plugin directory for developer workflow",
            "topics": [],
            "readme": None,
            "fallback_signals": {"root_files": ["package.json"], "root_dirs": ["plugins"], "manifests": {}},
        }

        result = extract_keywords(repo)

        self.assertTrue(result["technical_keyword"])


if __name__ == "__main__":
    unittest.main()
