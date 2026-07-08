---
name: github-trending-radar
description: Track GitHub Trending repositories and generate a Chinese executive AI Lab daily radar. Use when an agent needs to fetch daily, weekly, and monthly GitHub Trending repositories, enrich repository metadata, classify technical and business signals, score relevance and evidence quality, and produce HTML, Markdown, JSON, and visual briefing reports for AI Lab review or scheduled delivery.
---

# GitHub Trending Radar

Use this single OpenClaw skill to produce a Chinese executive AI Lab Daily Radar from GitHub Trending.

## Workflow

1. Install dependencies from `requirements.txt`.
2. Set `GITHUB_TOKEN` when available to improve GitHub API rate limits.
3. Run `python scripts/run_report.py --config config.example.yaml`.
4. Read outputs from `reports/latest/`.

## Output

The report generator creates:

- `report.html`
- `report.md`
- `report.json`
- `summary.png`
- `data/history/YYYY-MM-DD.json`

## Interpretation Focus

Evaluate repositories against AI Lab work directions:

- ToB AI 研发重构
- 需求整理到测试上线的全流程
- agent 训练框架，例如 OpenClaw、Hermes、Claude Code
- skills
- 知识库 / 知识图谱
- 数据安全
- 资源池

## Report Rules

- Keep numeric `relevance_score` and `confidence_score` in `report.json`.
- Show only Chinese level badges in HTML and Markdown: 高相关 / 可观察 / 低相关, and 证据充分 / 证据一般 / 证据不足.
- Always collect lightweight structure signals for each repo.
- Collect deep evidence only for matrix or high relevance repos.
- Treat API failures as partial evidence and continue.
