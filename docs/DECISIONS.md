# Decisions

Why things are the way they are, in plain language. Newest entries go at the bottom.

## 2026-12-17: Code lives in one package, `src/aagahi/`

The data, features, model and evaluation steps are separate folders inside one package. The same code can then be used by scripts, tests and Lambda functions without copying it.

## 2026-12-17: Downloaded data stays out of git

Raw and processed data can be large and can be rebuilt from the source. Only small results worth keeping are committed.

## 2026-12-17: Mumbai region, and nothing that runs all the time

The users are in India, so the app is deployed to `ap-south-1`. We have $120 of credits and want to spend under $25, so we only use services that charge when used. There is no NAT gateway and no always-on server.

## 2026-12-17: Python 3.10 on the laptop, Python 3.12 on Lambda

The development machine has Python 3.10. AWS lists 31 October 2026 as the deprecation date for Lambda's Python 3.10 runtime, so a new project should not start on it. Code must run on both versions. Lambda packages are built in Docker (`sam build --use-container`) so they match the Lambda environment.

## 2026-12-17: Forecasts are stored in DynamoDB, one row per district per date

The app's main question is "what is the forecast for this district tonight?". Using district and date as the key answers it directly. On-demand billing means an idle table costs next to nothing.
