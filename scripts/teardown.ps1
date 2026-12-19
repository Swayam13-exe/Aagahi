<#
Delete the Aagahi stack and everything in it (profile coldstart, ap-south-1).
Usage: powershell -File scripts/teardown.ps1            (asks you to type the stack name)
#>
param(
    [string]$StackName = "aagahi",
    [string]$ExpectedAccount = $env:AAGAHI_ACCOUNT_ID  # set locally, never committed
)
$ErrorActionPreference = "Stop"
$env:AWS_PROFILE = "coldstart"
$env:AWS_DEFAULT_REGION = "ap-south-1"
$env:SAM_CLI_TELEMETRY = "0"

$identity = aws sts get-caller-identity | ConvertFrom-Json
if ($LASTEXITCODE -ne 0) { throw "aws sts get-caller-identity failed" }
if (-not $ExpectedAccount) { throw "set `$env:AAGAHI_ACCOUNT_ID to the 12-digit AWS account id (kept out of git)" }
if ($identity.Account -ne $ExpectedAccount) { throw "wrong AWS account $($identity.Account), expected $ExpectedAccount" }

$answer = Read-Host "Type '$StackName' to delete the stack, its audio files, DynamoDB data and the image repository"
if ($answer -ne $StackName) { Write-Host "Cancelled."; exit 1 }

$bucket = aws cloudformation describe-stacks --stack-name $StackName `
    --query "Stacks[0].Outputs[?OutputKey=='AudioBucketName'].OutputValue | [0]" --output text
if ($LASTEXITCODE -eq 0 -and $bucket -and $bucket -ne "None") {
    aws s3 rm "s3://$bucket" --recursive | Out-Null
}
aws cloudformation delete-stack --stack-name $StackName
if ($LASTEXITCODE -ne 0) { throw "delete-stack failed" }
aws cloudformation wait stack-delete-complete --stack-name $StackName
if ($LASTEXITCODE -ne 0) { throw "stack did not delete cleanly; check the CloudFormation console" }

# 'sam deploy --resolve-image-repos' keeps the image repository in a companion stack
# ("<stack>-<hash>-CompanionStack"). Delete that stack, not the repository by hand, or
# CloudFormation and SAM disagree about whether the repository exists.
$companions = aws cloudformation list-stacks --stack-status-filter CREATE_COMPLETE UPDATE_COMPLETE ROLLBACK_COMPLETE `
    --query "StackSummaries[?starts_with(StackName, '$StackName-') && ends_with(StackName, '-CompanionStack')].StackName" --output text
foreach ($companion in ($companions -split "\s+" | Where-Object { $_ })) {
    aws cloudformation delete-stack --stack-name $companion
    aws cloudformation wait stack-delete-complete --stack-name $companion
    if ($LASTEXITCODE -ne 0) { throw "companion stack $companion did not delete cleanly" }
    Write-Host "deleted companion stack $companion (image repository)"
}
Write-Host "Stack $StackName deleted. SAM's shared bucket stack ('aws-sam-cli-managed-default') was left in place."
