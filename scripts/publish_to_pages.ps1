[CmdletBinding()]
param(
    [string] $SkillRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path,
    [string] $PublicRepo = $env:RADAR_PUBLIC_REPO
)

$ErrorActionPreference = "Stop"

$SkillRoot = (Resolve-Path $SkillRoot).Path
if ([string]::IsNullOrWhiteSpace($PublicRepo)) {
    $SiblingPublicRepo = Join-Path (Split-Path -Parent $SkillRoot) "github-trending-radar-public"
    if (Test-Path $SiblingPublicRepo) {
        $PublicRepo = $SiblingPublicRepo
    }
    else {
        throw "Missing public repo path. Pass -PublicRepo or set RADAR_PUBLIC_REPO to your GitHub Pages repo path."
    }
}
$PublicRepo = (Resolve-Path $PublicRepo).Path

$SourceHtml = Join-Path $SkillRoot "reports\latest\report.html"
$SourcePng = Join-Path $SkillRoot "reports\latest\summary.png"
$SourceJson = Join-Path $SkillRoot "reports\latest\report.json"

$TargetDir = Join-Path $PublicRepo "docs"
$TargetHtml = Join-Path $TargetDir "index.html"
$TargetPng = Join-Path $TargetDir "summary.png"
$ArchiveDir = Join-Path $TargetDir "archive"

function Invoke-NativeCommand {
    param(
        [Parameter(Mandatory = $true)]
        [string] $Description,

        [Parameter(Mandatory = $true)]
        [scriptblock] $Command
    )

    & $Command
    if ($LASTEXITCODE -ne 0) {
        throw "$Description failed with exit code $LASTEXITCODE."
    }
}

function Get-UnpushedCommitCount {
    $output = git -C $PublicRepo rev-list --count --right-only "@{upstream}...HEAD" 2>$null
    if ($LASTEXITCODE -ne 0) {
        return 0
    }

    return [int] $output
}

if (!(Test-Path $SourceHtml)) {
    throw "Missing report.html. Run scripts/run_report.py first."
}

if (!(Test-Path $SourcePng)) {
    throw "Missing summary.png. Run scripts/run_report.py first."
}

if (!(Test-Path $TargetDir)) {
    New-Item -ItemType Directory -Path $TargetDir | Out-Null
}

Copy-Item $SourceHtml $TargetHtml -Force
Copy-Item $SourcePng $TargetPng -Force

$archiveDate = Get-Date -Format "yyyy-MM-dd"
if (Test-Path $SourceJson) {
    try {
        $reportJson = Get-Content $SourceJson -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($reportJson.generated_at -match "^\d{4}-\d{2}-\d{2}") {
            $archiveDate = $Matches[0]
        }
    }
    catch {
        Write-Host "Could not parse report.json generated_at; using current date."
    }
}

$ArchiveDayDir = Join-Path $ArchiveDir $archiveDate
if (!(Test-Path $ArchiveDayDir)) {
    New-Item -ItemType Directory -Path $ArchiveDayDir -Force | Out-Null
}

Copy-Item $SourceHtml (Join-Path $ArchiveDayDir "index.html") -Force

if (Test-Path $ArchiveDir) {
    $todayArchiveDate = Get-Date -Format "yyyy-MM-dd"
    $archiveRows = Get-ChildItem $ArchiveDir -Directory |
        Where-Object { Test-Path (Join-Path $_.FullName "index.html") } |
        Sort-Object Name -Descending |
        ForEach-Object {
            $date = [System.Net.WebUtility]::HtmlEncode($_.Name)
            $todayBadge = if ($_.Name -eq $todayArchiveDate) { '<span class="today-pill">今日</span>' } else { '' }
            @"
        <li class="archive-card">
          <a class="archive-link" href="$date/">
            <span class="archive-date">$date</span>
            <span class="archive-meta">
              $todayBadge
              <span class="archive-action">打开报告 -&gt;</span>
            </span>
          </a>
        </li>
"@
        }
}
else {
    $archiveRows = @()
}

if (!$archiveRows) {
    $archiveRows = @("        <li class=`"empty`">暂无往期报告。</li>")
}

$archiveItems = $archiveRows -join "`n"
$ArchiveIndexHtml = @"
<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>AI Lab Daily Radar Archive</title>
  <style>
    :root {
      --bg: #F5F7FB;
      --bg-elev: #FFFFFF;
      --panel: #FFFFFF;
      --panel-hover: #FAFBFE;
      --border: #E7EBF2;
      --border-strong: #D9DFEA;
      --text-1: #111A2E;
      --text-2: #46506A;
      --text-3: #727D96;
      --accent: #3257E0;
      --accent-dim: rgba(50, 87, 224, .14);
      --accent-glow: rgba(50, 87, 224, .22);
      --pos: #0E9F6E;
    }
    * { box-sizing: border-box; }
    html { background: var(--bg); }
    body {
      margin: 0;
      background:
        radial-gradient(ellipse at 20% 0%, rgba(50, 87, 224, .055), transparent 45%),
        radial-gradient(ellipse at 100% 100%, rgba(14, 159, 110, .035), transparent 48%),
        linear-gradient(to right, rgba(17,26,46,.032) 1px, transparent 1px),
        linear-gradient(to bottom, rgba(17,26,46,.032) 1px, transparent 1px),
        var(--bg);
      background-size: auto, auto, 80px 80px, 80px 80px, auto;
      color: var(--text-1);
      font-family: "PingFang SC", "Noto Sans SC", "Source Han Sans SC", "Microsoft YaHei", system-ui, -apple-system, sans-serif;
      font-feature-settings: "tnum" 1, "cv11" 1;
      line-height: 1.6;
      -webkit-font-smoothing: antialiased;
    }
    main { max-width: 1040px; margin: 0 auto; padding: 38px 20px 64px; }
    .hero {
      border: 1px solid rgba(50, 87, 224, .22);
      border-radius: 6px;
      background:
        linear-gradient(180deg, rgba(50, 87, 224, .08), rgba(50, 87, 224, .018)),
        var(--bg-elev);
      color: var(--text-1);
      padding: 26px 24px;
      box-shadow: inset 0 1px 0 rgba(255,255,255,.72), 0 20px 48px rgba(16,24,43,.10);
    }
    .eyebrow {
      display: inline-flex;
      align-items: center;
      gap: 8px;
      margin-bottom: 12px;
      color: var(--accent);
      font-size: 13px;
      font-weight: 700;
      letter-spacing: 0;
    }
    .eyebrow::before {
      content: "";
      width: 8px;
      height: 8px;
      border-radius: 0;
      background: var(--accent);
      box-shadow: 0 0 12px var(--accent-glow);
    }
    h1 { margin: 0; color: var(--text-1); font-size: 32px; line-height: 1.18; font-weight: 650; }
    p { margin: 10px 0 0; max-width: 720px; color: var(--text-2); }
    .archive-panel {
      margin-top: 18px;
      background: var(--panel);
      border: 1px solid var(--border);
      border-radius: 6px;
      padding: 16px;
      box-shadow: inset 0 1px 0 rgba(255,255,255,.72);
    }
    .panel-title {
      display: flex;
      justify-content: space-between;
      gap: 12px;
      align-items: center;
      margin-bottom: 12px;
      color: var(--text-3);
      font-size: 13px;
    }
    .panel-title strong { color: var(--text-1); font-size: 16px; }
    ul { list-style: none; padding: 0; margin: 0; display: grid; gap: 10px; }
    .archive-card { margin: 0; }
    .archive-link {
      display: grid;
      grid-template-columns: minmax(0, 1fr) auto;
      gap: 14px;
      align-items: center;
      min-height: 66px;
      background: var(--bg-elev);
      border: 1px solid var(--border);
      border-radius: 6px;
      padding: 14px 16px;
      color: inherit;
      text-decoration: none;
      transition: border-color .16s ease, transform .16s ease, box-shadow .16s ease;
    }
    .archive-link:hover {
      background: var(--panel-hover);
      border-color: rgba(50, 87, 224, .34);
      transform: translateY(-1px);
      box-shadow: 0 0 22px rgba(50, 87, 224, .08);
    }
    .archive-date { font-size: 20px; font-weight: 720; color: var(--text-1); font-variant-numeric: tabular-nums; }
    .archive-meta { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; justify-content: flex-end; }
    .today-pill {
      border-radius: 999px;
      background: rgba(255, 255, 255, .10);
      border: 1px solid rgba(50, 87, 224, .24);
      color: var(--accent);
      padding: 4px 9px;
      font-size: 12px;
      font-weight: 800;
      white-space: nowrap;
      box-shadow: 0 0 0 1px rgba(255, 255, 255, .72) inset, 0 0 14px rgba(50, 87, 224, .12);
      backdrop-filter: blur(6px);
    }
    .archive-action {
      color: var(--accent);
      font-size: 13px;
      font-weight: 800;
      white-space: nowrap;
    }
    .empty { color: var(--text-3); background: var(--bg-elev); border: 1px solid var(--border); border-radius: 6px; padding: 14px 16px; }
    @media (max-width: 560px) {
      main { padding: 24px 12px 42px; }
      .hero { padding: 22px 18px; }
      h1 { font-size: 25px; }
      .archive-panel { padding: 12px; }
      .panel-title { display: block; }
      .archive-link { grid-template-columns: 1fr; gap: 8px; }
      .archive-meta { justify-content: flex-start; }
    }
  </style>
</head>
<body>
  <main>
    <section class="hero">
      <div class="eyebrow">GitHub Trending Radar</div>
      <h1>AI Lab Daily Radar Archive</h1>
      <p>往期 GitHub Trending 技术雷达报告，按生成日期倒序排列。</p>
    </section>
    <section class="archive-panel" aria-label="往期报告列表">
      <div class="panel-title">
        <strong>往期报告</strong>
        <span>HTML archive</span>
      </div>
      <ul>
$archiveItems
      </ul>
    </section>
  </main>
</body>
</html>
"@

if (!(Test-Path $ArchiveDir)) {
    New-Item -ItemType Directory -Path $ArchiveDir -Force | Out-Null
}
Set-Content -Path (Join-Path $ArchiveDir "index.html") -Value $ArchiveIndexHtml -Encoding UTF8

Invoke-NativeCommand "Staging public report files" {
    git -C $PublicRepo add docs
}

git -C $PublicRepo diff --cached --quiet
$diffExitCode = $LASTEXITCODE
if ($diffExitCode -eq 0) {
    $unpushedCommitCount = Get-UnpushedCommitCount
    if ($unpushedCommitCount -gt 0) {
        Invoke-NativeCommand "Pushing pending public report changes" {
            git -C $PublicRepo push
        }

        Write-Host "Published $unpushedCommitCount pending public report commit(s) to GitHub Pages repo."
        exit 0
    }

    Write-Host "No public report changes to publish."
    exit 0
}
elseif ($diffExitCode -ne 1) {
    throw "Checking staged public report changes failed with exit code $diffExitCode."
}

$timestamp = Get-Date -Format "yyyy-MM-dd HH:mm"
Invoke-NativeCommand "Committing public report changes" {
    git -C $PublicRepo commit -m "Update AI Lab radar report $timestamp"
}

Invoke-NativeCommand "Pushing public report changes" {
    git -C $PublicRepo push
}

Write-Host "Published latest report to GitHub Pages repo."
