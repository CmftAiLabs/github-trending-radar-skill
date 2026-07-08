# github-trending-radar-skill

本项目用于抓取 GitHub Trending daily / weekly / monthly 榜单，补充 GitHub API 信号，并生成面向 AI Lab 决策的中文技术雷达报告。

## 输出

```text
reports/latest/
  report.html
  report.md
  report.json
  summary.png

data/history/YYYY-MM-DD.json
```

`reports/latest/` 是本地生成产物，不提交到本仓库。发布到 GitHub Pages 时，脚本会把 HTML/PNG 复制到 public Pages 仓库的 `docs/` 目录。

## 安装

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## 环境变量

建议至少设置 GitHub token，避免 GitHub API 匿名限流：

```powershell
$env:GITHUB_TOKEN="<your_github_token>"
```

如果启用 `llm_polish.enabled: true`，还需要设置 OpenAI-compatible LLM endpoint：

```powershell
$env:NEWAPI_BASE_URL="https://your-openai-compatible-endpoint/v1"
$env:NEWAPI_API_KEY="<your_api_key>"
$env:RADAR_LLM_MODEL="your-model-name"
```

发布到 GitHub Pages 时，设置 public Pages 仓库路径。也可以把 public 仓库 clone 到本仓库同级目录并命名为 `github-trending-radar-public`，脚本会自动识别。

```powershell
$env:RADAR_PUBLIC_REPO="C:\path\to\github-trending-radar-public"
```

## 配置

- `config.example.yaml`: 示例配置，默认关闭 LLM polish。
- `config.local.yaml`: 可提交的默认本地配置，不包含任何密钥；密钥只从环境变量读取。
- `config.private.yaml`: 私有覆盖配置文件名，已加入 `.gitignore`。如果以后确实需要本地私有配置，请通过 `--config` 或 `-ConfigPath` 显式指定。

不要把 API key、GitHub token 或其他 secret 写入 YAML。

## 生成报告

```powershell
.\.venv\Scripts\python.exe scripts\run_report.py --config config.local.yaml
```

## 发布到 GitHub Pages

先生成报告，再发布：

```powershell
.\scripts\publish_to_pages.ps1 -PublicRepo "C:\path\to\github-trending-radar-public"
```

一键生成并发布：

```powershell
.\scripts\daily_publish.ps1 -PublicRepo "C:\path\to\github-trending-radar-public"
```

`daily_publish.ps1` 默认优先使用 `.venv\Scripts\python.exe`，没有虚拟环境时退到 `python`。也可以显式指定：

```powershell
.\scripts\daily_publish.ps1 -PythonExe "C:\path\to\python.exe" -PublicRepo "C:\path\to\github-trending-radar-public"
```

## 测试

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests
```

## OpenClaw Skill

根目录的 `SKILL.md` 是 OpenClaw skill 入口。当前保持为单一 skill，内部通过 `scripts/` 模块拆分抓取、关键词抽取、可信度评分、相关性评分、报告聚合和渲染逻辑。
