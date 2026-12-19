<#
Fast path: update only the API Lambda's code (app.py, the public JSON in data/, and the web/ app).
Usage: powershell -File scripts/deploy_web.ps1

Use it when only web/ (or the API's static data) changed. It does not touch the CloudFormation stack, IAM,
the schedule, the forecast container image or the alert subscription, so it needs no AlertEmail.
The code it uploads is the same set of files SAM packages for the API function (lambdas/api after staging),
so the next full scripts/deploy.ps1 run brings CloudFormation's record back in line with the same files.
Stops at the first failing step.
#>
param(
    [string]$FunctionName = "aagahi-api",
    [string]$ExpectedAccount = $env:AAGAHI_ACCOUNT_ID  # set locally, never committed
)
$ErrorActionPreference = "Stop"
$env:AWS_PROFILE = "coldstart"
$env:AWS_DEFAULT_REGION = "ap-south-1"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$Python = Join-Path $Root ".venv\Scripts\python.exe"

function Step($name, [scriptblock]$block) {
    Write-Host "`n== $name" -ForegroundColor Cyan
    $previous = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    & $block
    $ErrorActionPreference = $previous
    if ($LASTEXITCODE -ne 0) { throw "step failed: $name (exit code $LASTEXITCODE)" }
}

$identity = aws sts get-caller-identity | ConvertFrom-Json
if ($LASTEXITCODE -ne 0) { throw "aws sts get-caller-identity failed" }
if (-not $ExpectedAccount) { throw "set `$env:AAGAHI_ACCOUNT_ID to the 12-digit AWS account id (kept out of git)" }
if ($identity.Account -ne $ExpectedAccount) { throw "wrong AWS account $($identity.Account), expected $ExpectedAccount" }

# Only replace code on the function this stack created, with the runtime and handler it expects.
$fn = aws lambda get-function-configuration --function-name $FunctionName | ConvertFrom-Json
if ($LASTEXITCODE -ne 0) { throw "function $FunctionName not found: run scripts/deploy.ps1 first" }
if ($fn.Runtime -ne "python3.12" -or $fn.Handler -ne "app.handler") { throw "unexpected function config: $($fn.Runtime) $($fn.Handler)" }

Step "tests" { & $Python -m pytest -q }
Step "stage API data and web files" { & $Python scripts/stage_api_data.py }

$zip = Join-Path $env:TEMP "aagahi-api-code.zip"
Step "zip lambdas/api" {
    & $Python -c "import sys, zipfile, pathlib; src = pathlib.Path('lambdas/api'); z = zipfile.ZipFile(sys.argv[1], 'w', zipfile.ZIP_DEFLATED); [z.write(p, p.relative_to(src).as_posix()) for p in sorted(src.rglob('*')) if p.is_file() and '__pycache__' not in p.parts]; z.close(); print(sys.argv[1], len(z.namelist()), 'files')" $zip
}
Step "update function code" { aws lambda update-function-code --function-name $FunctionName --zip-file "fileb://$zip" --query "{version:Version,size:CodeSize,sha:CodeSha256}" --output table }
Step "wait until the update is live" { aws lambda wait function-updated --function-name $FunctionName }

$site = (Get-Content (Join-Path $Root "web\config.json") -Raw | ConvertFrom-Json).siteUrl
foreach ($path in @("/", "/health", "/assets/app.js")) {
    $r = Invoke-WebRequest -UseBasicParsing -Uri ($site + $path)
    Write-Host ("{0,-16} {1} {2}" -f $path, $r.StatusCode, $r.Headers["Content-Type"])
    if ($r.StatusCode -ne 200) { throw "$path returned $($r.StatusCode)" }
}
Remove-Item $zip -ErrorAction SilentlyContinue
Write-Host "`nUpdated $FunctionName. Site: $site"
