<#
Delete the Aagahi stack and everything in it (profile coldstart, ap-south-1).
Usage: powershell -File scripts/teardown.ps1            (asks you to type the stack name)
#>
param(
    [string]$StackName = "aagahi",
    [string]$ExpectedAccount = "965847494495"
)
$ErrorActionPreference = "Stop"
$env:AWS_PROFILE = "coldstart"
$env:AWS_DEFAULT_REGION = "ap-south-1"
$env:SAM_CLI_TELEMETRY = "0"

$identity = aws sts get-caller-identity | ConvertFrom-Json
if ($LASTEXITCODE -ne 0) { throw "aws sts get-caller-identity failed" }
if ($identity.Account -ne $ExpectedAccount) { throw "wrong AWS account $($identity.Account), expected $ExpectedAccount" }

$answer = Read-Host "Type '$StackName' to delete the stack, its audio files, DynamoDB data and ECR images"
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

# The image repository and the artifact bucket are created by 'sam deploy' outside the stack.
$repos = aws ecr describe-repositories --query "repositories[?contains(repositoryName, '$StackName')].repositoryName" --output text
foreach ($repo in ($repos -split "\s+" | Where-Object { $_ })) {
    aws ecr delete-repository --repository-name $repo --force | Out-Null
    Write-Host "deleted ECR repository $repo"
}
Write-Host "Stack $StackName deleted. SAM's shared bucket stack ('aws-sam-cli-managed-default') was left in place."
