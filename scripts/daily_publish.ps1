[CmdletBinding()]
param(
    [string] $SkillRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path,
    [string] $PublicRepo = $env:RADAR_PUBLIC_REPO,
    [string] $ConfigPath = "",
    [string] $PythonExe = ""
)

$ErrorActionPreference = "Stop"

$SkillRoot = (Resolve-Path $SkillRoot).Path
if ([string]::IsNullOrWhiteSpace($ConfigPath)) {
    $LocalConfig = Join-Path $SkillRoot "config.local.yaml"
    $ExampleConfig = Join-Path $SkillRoot "config.example.yaml"
    if (Test-Path $LocalConfig) {
        $ConfigPath = $LocalConfig
    }
    else {
        $ConfigPath = $ExampleConfig
    }
}
else {
    $ConfigPath = (Resolve-Path $ConfigPath).Path
}

if ([string]::IsNullOrWhiteSpace($PythonExe)) {
    $VenvPython = Join-Path $SkillRoot ".venv\Scripts\python.exe"
    if (Test-Path $VenvPython) {
        $PythonExe = $VenvPython
    }
    else {
        $PythonExe = "python"
    }
}

$LogDir = Join-Path $SkillRoot "logs"
$Timestamp = Get-Date -Format "yyyyMMdd_HHmmss"
$LogPath = Join-Path $LogDir "daily_publish_$Timestamp.log"

if (!(Test-Path $LogDir)) {
    New-Item -ItemType Directory -Path $LogDir -Force | Out-Null
}

function Invoke-Step {
    param(
        [Parameter(Mandatory = $true)]
        [string] $Name,
        [Parameter(Mandatory = $true)]
        [scriptblock] $Command
    )

    Write-Host "[$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')] START $Name"
    & $Command
    if ($LASTEXITCODE -ne 0) {
        throw "$Name failed with exit code $LASTEXITCODE"
    }
    Write-Host "[$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')] DONE  $Name"
}

Start-Transcript -Path $LogPath -Force
try {
    Set-Location $SkillRoot

    Invoke-Step "Generate report" {
        & $PythonExe ".\scripts\run_report.py" "--config" $ConfigPath
    }

    Invoke-Step "Publish to GitHub Pages" {
        & ".\scripts\publish_to_pages.ps1" -SkillRoot $SkillRoot -PublicRepo $PublicRepo
    }

    Write-Host "[$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')] Daily publish completed."
}
finally {
    Stop-Transcript
}
