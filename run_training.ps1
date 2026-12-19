
$ErrorActionPreference = "Stop"

# ============================================================
# PE INSIGHT LAB - ONE COMMAND TRAINING PIPELINE
# DikeDataset -> Audit -> Extract -> Split -> LightGBM + CatBoost
# ============================================================

$PROJECT = "E:\PEInsightLab"
$DATA = "E:\PEInsightData"
$PYTHON = "$PROJECT\.venv311\Scripts\python.exe"

$DIKE = "$DATA\DikeDataset"
$FILES = "$DIKE\files"

$RUN_ID = Get-Date -Format "yyyyMMdd-HHmmss"
$RUN_DIR = "$DATA\TrainingRuns\$RUN_ID"

$AUDIT_DIR = "$RUN_DIR\audit"
$DERIVED_DIR = "$RUN_DIR\derived"
$MODEL_DIR = "$RUN_DIR\models"

$AUDIT = "$AUDIT_DIR\dike-audit.json"
$DATASET = "$DERIVED_DIR\dike.npz"
$SPLIT = "$DERIVED_DIR\split.json"
$LOG = "$RUN_DIR\training.log"

# ------------------------------------------------------------
# LOGGING
# ------------------------------------------------------------

function Write-Log {
    param([string]$Message)

    $line = "[$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')] $Message"

    Add-Content -LiteralPath $LOG -Value $line
    Write-Host $line
}

function Show-Stage {
    param(
        [int]$Percent,
        [string]$Message
    )

    Write-Progress `
        -Activity "PE Insight Lab - Training" `
        -Status "$Percent% - $Message" `
        -PercentComplete $Percent

    Write-Host ""
    Write-Host "[$Percent%] $Message" -ForegroundColor Cyan
}

# ------------------------------------------------------------
# PYTHON CLI
# ------------------------------------------------------------

function Invoke-ResearchCLI {
    param(
        [string]$StepName,
        [string[]]$Arguments,
        [int]$Progress
    )

    Show-Stage $Progress $StepName
    Write-Log "START: $StepName"

    & $PYTHON -u -m research.cli @Arguments 2>&1 |
        ForEach-Object {
            $line = "$_"
            Write-Host $line
            Add-Content -LiteralPath $LOG -Value $line
        }

    $code = $LASTEXITCODE

    if ($code -ne 0) {
        Write-Log "FAILED: $StepName - Exit code: $code"
        throw "Pipeline stopped at: $StepName"
    }

    Write-Log "COMPLETED: $StepName"
}

# ------------------------------------------------------------
# PATCH AUDIT READ ERRORS SAFELY
# ------------------------------------------------------------

function Repair-DikeAuditReader {

    $DATA_PY = Join-Path $PROJECT "research\data.py"

    if (!(Test-Path -LiteralPath $DATA_PY)) {
        throw "Missing source file: $DATA_PY"
    }

    $patcher = @'
from pathlib import Path
from datetime import datetime
import shutil
import sys
import py_compile

target = Path(sys.argv[1])
source = target.read_text(encoding="utf-8")

marker = "AUTO_PATCH_DIKE_READ_ERRORS_V1"

if marker in source:
    py_compile.compile(str(target), doraise=True)
    print("AUDIT_PATCH: already installed")
    raise SystemExit(0)

old = """    for path in files:
        counts["input_files"] += 1
        sha = file_hash(path)
        item = {"path": str(path), "sha256": sha, "size": path.stat().st_size}
"""

new = """    # AUTO_PATCH_DIKE_READ_ERRORS_V1
    for path in files:
        counts["input_files"] += 1
        item = {"path": str(path), "sha256": None, "size": None}

        # Record files that Windows security prevents us from reading.
        # Never attempt to bypass Defender or restore blocked samples.
        try:
            item["size"] = path.stat().st_size
            sha = file_hash(path)
            item["sha256"] = sha
        except OSError as exc:
            item.update(
                status="read_error",
                error={
                    "type": type(exc).__name__,
                    "errno": exc.errno,
                    "message": str(exc)
                },
                label_status="unverifiable_label",
                label_sources=[],
                accepted=False
            )
            counts["read_error"] += 1
            counts["unverifiable_label"] += 1
            rows.append(item)
            continue
"""

count = source.count(old)

if count != 1:
    print(
        "PATCH_ABORTED: expected exactly one original audit block; "
        f"found {count}. Source was not modified."
    )
    raise SystemExit(2)

backup = target.with_name(
    target.name + ".bak-" + datetime.now().strftime("%Y%m%d-%H%M%S")
)

shutil.copy2(target, backup)

updated = source.replace(old, new, 1)
target.write_text(updated, encoding="utf-8")

try:
    py_compile.compile(str(target), doraise=True)
except Exception:
    shutil.copy2(backup, target)
    raise

print("AUDIT_PATCH: applied successfully")
print("BACKUP:", backup)
print("PYTHON_SYNTAX: OK")
'@

    $patchFile = Join-Path $RUN_DIR "patch_dike_audit.py"
    [System.IO.File]::WriteAllText(
        $patchFile,
        $patcher,
        [System.Text.UTF8Encoding]::new($false)
    )

    Write-Log "Checking Dike audit read-error handling"

    & $PYTHON $patchFile $DATA_PY 2>&1 |
        ForEach-Object {
            Write-Host "$_"
            Add-Content -LiteralPath $LOG -Value "$_"
        }

    if ($LASTEXITCODE -ne 0) {
        throw "Could not safely patch or validate research\data.py"
    }
}

# ============================================================
# MAIN
# ============================================================

Clear-Host

Write-Host "===================================================="
Write-Host "          PE INSIGHT LAB - TRAINING"
Write-Host "          Historical workflow: 2026-11-02"
Write-Host "===================================================="

New-Item -ItemType Directory -Force -Path `
    $RUN_DIR, $AUDIT_DIR, $DERIVED_DIR, $MODEL_DIR | Out-Null

New-Item -ItemType File -Force -Path $LOG | Out-Null

try {

    # --------------------------------------------------------
    # 1. PREFLIGHT
    # --------------------------------------------------------

    Show-Stage 5 "Checking environment"

    if (!(Test-Path -LiteralPath $PROJECT)) {
        throw "Project folder not found: $PROJECT"
    }

    if (!(Test-Path -LiteralPath $PYTHON)) {
        throw "Python environment not found: $PYTHON"
    }

    if (!(Test-Path -LiteralPath $FILES)) {
        throw "DikeDataset files folder not found: $FILES"
    }

    $BenignCSV = Get-ChildItem -LiteralPath $DIKE `
        -Filter "benign.csv" -File -Recurse |
        Select-Object -First 1

    $MalwareCSV = Get-ChildItem -LiteralPath $DIKE `
        -Filter "malware.csv" -File -Recurse |
        Select-Object -First 1

    if (!$BenignCSV) {
        throw "benign.csv not found"
    }

    if (!$MalwareCSV) {
        throw "malware.csv not found"
    }

    $pythonVersion = & $PYTHON --version 2>&1
    Write-Log "Python: $pythonVersion"
    Write-Log "Project: $PROJECT"
    Write-Log "Dike files: $FILES"
    Write-Log "Benign labels: $($BenignCSV.FullName)"
    Write-Log "Malware labels: $($MalwareCSV.FullName)"
    Write-Log "Run directory: $RUN_DIR"

    $env:PELAB_ENVIRONMENT = "vm-isolated"
    $env:PELAB_DATA_DIR = $RUN_DIR
    $env:PELAB_MODEL_DIR = $MODEL_DIR

    Set-Location $PROJECT

    # --------------------------------------------------------
    # 2. REPAIR AUDIT READER
    # --------------------------------------------------------

    Show-Stage 10 "Checking and repairing Audit reader"
    Repair-DikeAuditReader

    # --------------------------------------------------------
    # 3. AUDIT DIKE
    # --------------------------------------------------------

    Invoke-ResearchCLI `
        -StepName "Auditing DikeDataset" `
        -Progress 15 `
        -Arguments @(
            "audit-dike",
            "--root", $FILES,
            "--labels", $BenignCSV.FullName,
            "--labels", $MalwareCSV.FullName,
            "--environment", "vm-isolated",
            "--output", $AUDIT
        )

    if (!(Test-Path -LiteralPath $AUDIT)) {
        throw "Audit manifest was not created"
    }

    # --------------------------------------------------------
    # 4. EXTRACT FEATURES
    # --------------------------------------------------------

    Invoke-ResearchCLI `
        -StepName "Extracting PE features" `
        -Progress 35 `
        -Arguments @(
            "extract-dike",
            "--audit", $AUDIT,
            "--environment", "vm-isolated",
            "--output", $DATASET
        )

    if (!(Test-Path -LiteralPath $DATASET)) {
        throw "Dike feature dataset was not created"
    }

    # --------------------------------------------------------
    # 5. CREATE TRAIN / HOLDOUT SPLIT
    # --------------------------------------------------------

    Invoke-ResearchCLI `
        -StepName "Creating training split" `
        -Progress 45 `
        -Arguments @(
            "split",
            "--dataset", $DATASET,
            "--output", $SPLIT
        )

    if (!(Test-Path -LiteralPath $SPLIT)) {
        throw "Split manifest was not created"
    }

    # --------------------------------------------------------
    # 6. TRAIN LIGHTGBM + CATBOOST
    # --------------------------------------------------------

    Show-Stage 50 "Training LightGBM and CatBoost"
    Write-Log "Starting both algorithms"

    & $PYTHON -u -m research.cli train `
        --dataset $DATASET `
        --split $SPLIT `
        --algorithm both 2>&1 |
        ForEach-Object {
            $line = "$_"
            Write-Host $line
            Add-Content -LiteralPath $LOG -Value $line

            if ($line -match "Trial\s+\d+.*(finished|complete)") {
                Write-Host "[OPTUNA] $line" -ForegroundColor Yellow
            }
        }

    $code = $LASTEXITCODE

    if ($code -ne 0) {
        throw "Training failed with exit code $code"
    }

    # --------------------------------------------------------
    # 7. COMPLETE
    # --------------------------------------------------------

    Show-Stage 100 "Training completed"

    Write-Log "TRAINING COMPLETED"
    Write-Log "Output: $RUN_DIR"

    Write-Progress -Activity "PE Insight Lab - Training" -Completed

    Write-Host ""
    Write-Host "===================================================="
    Write-Host "              TRAINING COMPLETED"
    Write-Host "===================================================="
    Write-Host "Results : $RUN_DIR"
    Write-Host "Models  : $MODEL_DIR"
    Write-Host "Log     : $LOG"

}
catch {

    Write-Host ""
    Write-Host "===================================================="
    Write-Host "               TRAINING STOPPED"
    Write-Host "====================================================" -ForegroundColor Red
    Write-Host $_.Exception.Message -ForegroundColor Red

    if (Test-Path -LiteralPath $LOG) {
        Write-Log "ERROR: $($_.Exception.Message)"
        Write-Host "Log: $LOG"
    }

    Write-Progress -Activity "PE Insight Lab - Training" -Completed
    exit 1
}
