<#
Deploy the Aagahi backend to AWS (profile coldstart, ap-south-1).
Usage: powershell -File scripts/deploy.ps1 -AlertEmail you@example.com
Stops at the first failing step. Gates: tests (including the serve-path parity test) must pass,
and the image build runs the in-image model check.
#>
param(
    [Parameter(Mandatory = $true)][string]$AlertEmail,
    [string]$StackName = "aagahi",
    [string]$ExpectedAccount = "965847494495"
)
$ErrorActionPreference = "Stop"
$env:AWS_PROFILE = "coldstart"
$env:AWS_DEFAULT_REGION = "ap-south-1"
$env:SAM_CLI_TELEMETRY = "0"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$Python = Join-Path $Root ".venv\Scripts\python.exe"

function Step($name, [scriptblock]$block) {
    Write-Host "`n== $name" -ForegroundColor Cyan
    # Windows PowerShell 5.1 turns native stderr text into errors; rely on exit codes instead.
    $previous = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    & $block
    $ErrorActionPreference = $previous
    if ($LASTEXITCODE -ne 0) { throw "step failed: $name (exit code $LASTEXITCODE)" }
}

$identity = aws sts get-caller-identity | ConvertFrom-Json
if ($LASTEXITCODE -ne 0) { throw "aws sts get-caller-identity failed" }
if ($identity.Account -ne $ExpectedAccount) { throw "wrong AWS account $($identity.Account), expected $ExpectedAccount" }
Write-Host "AWS account $($identity.Account) as $($identity.Arn)"

Step "tests (includes the serve-path parity gate)" { & $Python -m pytest -q }
Step "stage API data" { & $Python scripts/stage_api_data.py }
Step "validate template" { sam validate --lint --template-file infra/template.yaml --region ap-south-1 }
Step "build (container image; runs the in-image model check)" { sam build --template-file infra/template.yaml }
Step "deploy" {
    sam deploy --stack-name $StackName --region ap-south-1 --profile coldstart `
        --capabilities CAPABILITY_IAM --resolve-image-repos --resolve-s3 `
        --no-confirm-changeset --no-fail-on-empty-changeset `
        --tags project=agahi --parameter-overrides "AlertEmail=$AlertEmail"
}

$outputs = @{}
(aws cloudformation describe-stacks --stack-name $StackName --query "Stacks[0].Outputs" | ConvertFrom-Json) |
    ForEach-Object { $outputs[$_.OutputKey] = $_.OutputValue }

# Public values the web app reads (safe to commit).
$config = [ordered]@{ apiBaseUrl = $outputs.ApiUrl; siteUrl = $outputs.SiteUrl; region = "ap-south-1" }
$config | ConvertTo-Json | Set-Content -Path (Join-Path $Root "web\config.json") -Encoding utf8

Step "upload site" {
    aws s3 cp web/index.html "s3://$($outputs.SiteBucketName)/index.html" --content-type "text/html; charset=utf-8" --cache-control "max-age=60"
    aws s3 cp web/config.json "s3://$($outputs.SiteBucketName)/config.json" --content-type "application/json" --cache-control "max-age=60"
}
Step "invalidate CloudFront" { aws cloudfront create-invalidation --distribution-id $outputs.DistributionId --paths "/index.html" "/config.json" --query "Invalidation.Status" }

# Keep only the newest 3 images in the SAM-managed repository (best effort).
$repo = aws ecr describe-repositories --query "repositories[?contains(repositoryName, 'aagahi')].repositoryName | [0]" --output text
if ($repo -and $repo -ne "None") {
    $policy = '{"rules":[{"rulePriority":1,"description":"keep 3","selection":{"tagStatus":"any","countType":"imageCountMoreThan","countNumber":3},"action":{"type":"expire"}}]}'
    aws ecr put-lifecycle-policy --repository-name $repo --lifecycle-policy-text $policy | Out-Null
}

Write-Host "`nAPI base URL : $($outputs.ApiUrl)"
Write-Host "CloudFront   : $($outputs.SiteUrl)"
Write-Host "Written to web/config.json"
Write-Host "If AlertEmail is new, click the confirmation link AWS sent to $AlertEmail."
