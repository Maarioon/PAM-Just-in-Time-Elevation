# PAM-Just-in-Time-Elevation: step-by-step guide

> Follow this document from top to bottom and you will have the whole project running on your own machine, understand every moving part, and know exactly what to change to build your own version. Commands are given for **Windows PowerShell** and for **macOS / Linux (bash)** wherever they differ.

## Contents

1. [What you are building](#what-you-are-building)
2. [Prerequisites](#prerequisites)
3. [Get the code](#get-the-code)
4. [Project map: what every file is for](#project-map-what-every-file-is-for)
5. [Set up your local environment](#set-up-your-local-environment)
6. [Build and understand it, step by step](#build-and-understand-it-step-by-step)
7. [Deploy the infrastructure](#deploy-the-infrastructure)
8. [Verify it works](#verify-it-works)
9. [How the CI pipeline protects you](#how-the-ci-pipeline-protects-you)
10. [Make it your own](#make-it-your-own)
11. [Troubleshooting](#troubleshooting)
12. [Clean up](#clean-up)
13. [Further reading](#further-reading)

## What you are building

No standing administrators. Engineers sign in with a read-only operator identity and **elevate for up to one hour** when they have a reason, with MFA and a ticket ID. Every elevation, and every API call made inside an elevated session, is evaluated in near real time and alerts when it looks wrong.

![Architecture](architecture.svg)

*Figure 1: the architecture you will assemble. The same diagram, with a written walkthrough of every box and arrow, is in [architecture.md](architecture.md).*

| | |
|---|---|
| Difficulty | Intermediate |
| Time to reproduce | 3 to 5 hours including cloud deployment |
| What you need | Git, Python 3.11+, Terraform 1.5+, AWS CLI v2 |
| Cloud cost | Deploying the Terraform creates billable AWS resources; see [Clean up](#clean-up). Running the tests costs nothing. |

**How much has been verified.** `terraform validate` passes for the Terraform in this repo, but it has **not** been applied to a real AWS account by the author, so read the plan carefully before you apply. Anything not listed here is a design described in the documentation rather than something measured.

## Prerequisites

Install each tool below, then run its check command. Every check should print a version number rather than an error.

| Tool | Windows (PowerShell) | macOS (Homebrew) | Check |
|---|---|---|---|
| Git | `winget install --id Git.Git -e` | `brew install git` | `git --version` |
| Python 3.12+ | `winget install --id Python.Python.3.12 -e` | `brew install python@3.12` | `python --version` |
| Terraform 1.6.0+ | `winget install --id Hashicorp.Terraform -e` | `brew install hashicorp/tap/terraform` | `terraform version` |
| AWS CLI v2 | `winget install --id Amazon.AWSCLI -e` | `brew install awscli` | `aws --version` |

On Linux use your package manager (`apt`, `dnf`, ...) or the vendor's download page for the same tools.

**An AWS account** is also required for the deployment steps. Create one at <https://aws.amazon.com>, then create an IAM user or SSO profile for yourself (do not use the root user for daily work), and configure it:

```bash
aws configure sso        # recommended: short-lived credentials
# or: aws configure         # access key + secret for an IAM user
aws sts get-caller-identity   # prints the account you are about to change
```
Always run that last command before `terraform apply`. It prints the account ID and ARN that Terraform will act on. **Never paste that account ID into a public repository, issue or screenshot.**

## Get the code

```bash
git clone https://github.com/Maarioon/PAM-Just-in-Time-Elevation.git
cd PAM-Just-in-Time-Elevation
```
Look around before you run anything:

```bash
ls            # macOS / Linux
dir           # Windows
```
## Project map: what every file is for

| Path | What it is |
|---|---|
| `.editorconfig` | Editor formatting rules |
| `.github/workflows/ci.yml` | GitHub Actions pipeline (lint, test, validate on every push and pull request) |
| `.gitignore` | Files Git must never track (virtualenvs, state, secrets) |
| `LICENSE` | MIT license |
| `README.md` | Project overview |
| `cli/jit_elevate.py` | Request a time-boxed elevation: STS AssumeRole with MFA and a ticket in SourceIdentity. |
| `docs/architecture.md` | Documentation |
| `docs/architecture.svg` | Architecture diagram (vector) |
| `docs/runbook.md` | Documentation |
| `lambda/session_evaluator/handler.py` | Evaluate CloudTrail events for elevated-role sessions and alert on suspicious ones. |
| `terraform/.terraform.lock.hcl` | Pinned provider checksums (commit this file) |
| `terraform/detect.tf` | Terraform configuration (12 resources) |
| `terraform/outputs.tf` | Terraform configuration (3 outputs) |
| `terraform/roles.tf` | Terraform configuration (5 resources) |
| `terraform/variables.tf` | Terraform configuration (6 variables) |
| `terraform/versions.tf` | Terraform and provider version pins |
| `tests/conftest.py` | pytest configuration so tests can import the project from the repo root |
| `tests/requirements.txt` | Python dependencies |
| `tests/test_evaluator.py` | Unit tests (11 test functions) |

## Set up your local environment

**Step 1. Create an isolated Python environment** so this project's packages do not mix with anything else on your machine.

Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```
If PowerShell refuses to run the script, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once and retry.

macOS / Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
```
Your prompt now starts with `(.venv)`. Everything you install from here stays inside this folder.

**Step 2. Install the dependencies.**

```bash
pip install pytest
```
**Step 3. Run the tests.** This is the quickest way to prove your environment is correct.

```bash
python -m pytest -v
```
Read the first failure message in the output; it tells you which dependency or setting is missing.

## Build and understand it, step by step

This is the heart of the guide. Each step explains **what** you are building, **why** it is designed that way, and shows the real code from this repository so you can copy the approach for your own project.

### Step 1. Request a time-boxed elevation: STS AssumeRole with MFA and a ticket in SourceIdentity.

**What and why.** Request a time-boxed elevation: STS AssumeRole with MFA and a ticket in SourceIdentity.

**Files for this step:** `cli/jit_elevate.py`

`cli/jit_elevate.py` explained: Request a time-boxed elevation: STS AssumeRole with MFA and a ticket in SourceIdentity.

| Name | Kind | Signature | Notes |
|---|---|---|---|
| `main` | def | `() -> int` | see source |

**Reading guide.** Read the code in this order; each entry says what the function takes, what it decides, what it calls and what it gives back, so you can follow the logic before reading the lines.

- `main` (line 13)
  - **Decides on** `not TICKET_RE.match(a.ticket)`; `not 900 <= a.duration <= 3600`; `a.format == 'json'`
  - **Calls** `ArgumentParser`, `add_argument`, `parse_args`, `match`, `print`, `assume_role`, `dumps`, `client`
  - **Returns** `0`; `2`

<details>
<summary><code>cli/jit_elevate.py</code> (56 lines) &mdash; click to read the full file</summary>

```python
#!/usr/bin/env python3
"""Request a time-boxed elevation: STS AssumeRole with MFA and a ticket in SourceIdentity."""
import argparse
import json
import re
import sys

import boto3

TICKET_RE = re.compile(r"^[A-Z][A-Z0-9]+-[0-9]+$")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--role-arn", required=True)
    ap.add_argument("--mfa-serial", required=True)
    ap.add_argument("--mfa-code", required=True)
    ap.add_argument("--ticket", required=True, help="e.g. OPS-4821; becomes SourceIdentity")
    ap.add_argument("--duration", type=int, default=3600, help="seconds, max 3600")
    ap.add_argument("--format", choices=["env", "json"], default="env")
    a = ap.parse_args()

    if not TICKET_RE.match(a.ticket):
        print(f"ticket {a.ticket!r} does not look like a ticket ID (expected e.g. OPS-4821)", file=sys.stderr)
        return 2
    if not 900 <= a.duration <= 3600:
        print("duration must be between 900 and 3600 seconds", file=sys.stderr)
        return 2

    resp = boto3.client("sts").assume_role(
        RoleArn=a.role_arn,
        RoleSessionName=a.ticket.lower(),
        DurationSeconds=a.duration,
        SerialNumber=a.mfa_serial,
        TokenCode=a.mfa_code,
        SourceIdentity=a.ticket,
    )["Credentials"]

    if a.format == "json":  # credential_process format
        print(json.dumps({
            "Version": 1,
            "AccessKeyId": resp["AccessKeyId"],
            "SecretAccessKey": resp["SecretAccessKey"],
            "SessionToken": resp["SessionToken"],
            "Expiration": resp["Expiration"].isoformat(),
        }))
    else:
        print(f"export AWS_ACCESS_KEY_ID={resp['AccessKeyId']}")
        print(f"export AWS_SECRET_ACCESS_KEY={resp['SecretAccessKey']}")
        print(f"export AWS_SESSION_TOKEN={resp['SessionToken']}")
        print(f"# expires {resp['Expiration'].isoformat()} - ticket {a.ticket}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

</details>

**Checkpoint 1.** Run `python -m pytest -v` again; the tests that exercise these files must still pass. If a test fails, the failure message names the exact function and the expected value.

### Step 2. Evaluate CloudTrail events for elevated-role sessions and alert on suspicious ones.

**What and why.** Evaluate CloudTrail events for elevated-role sessions and alert on suspicious ones.

**Files for this step:** `lambda/session_evaluator/handler.py`

`lambda/session_evaluator/handler.py` explained: Evaluate CloudTrail events for elevated-role sessions and alert on suspicious ones. `evaluate()` is a pure function so it can be unit-tested without AWS.

| Name | Kind | Signature | Notes |
|---|---|---|---|
| `_parse_time` | def | `(value: str) -> datetime` | see source |
| `is_business_hours` | def | `(when: datetime) -> bool` | see source |
| `evaluate` | def | `(event: dict) -> list[dict]` | see source |
| `lambda_handler` | def | `(event, _context=None)` | see source |

**Reading guide.** Read the code in this order; each entry says what the function takes, what it decides, what it calls and what it gives back, so you can follow the logic before reading the lines.

- `_parse_time` (line 24)
  - **Takes** `value` (`str`)
  - **Calls** `fromisoformat`, `replace`
  - **Returns** `datetime.fromisoformat(value.replace('Z', '+00:00'))`
- `is_business_hours` (line 28)
  - **Takes** `when` (`datetime`)
  - **Calls** `astimezone`, `weekday`
  - **Returns** `local.weekday() < 5 and START <= local.hour < END`
- `evaluate` (line 33)
  - **Takes** `event` (`dict`)
  - **Decides on** `name == 'AssumeRole'`; `not ticket or not TICKET_RE.match(ticket)`; `mfa != 'true'`; `d.get('eventTime') and (not is_business_hours(_parse_time(d['eventTime'])))`
  - **Calls** `match`, `is_business_hours`, `_parse_time`
  - **Returns** `findings`
- `lambda_handler` (line 72)
  - **Takes** `event`, `_context`
  - **Decides on** `not findings`; `topic`
  - **Calls** `evaluate`, `info`, `warning`, `publish`, `dumps`, `any`, `client`
  - **Returns** `{'findings': len(findings)}`; `{'findings': 0}`

<details>
<summary><code>lambda/session_evaluator/handler.py</code> (92 lines) &mdash; click to read the full file</summary>

```python
"""Evaluate CloudTrail events for elevated-role sessions and alert on suspicious ones.

`evaluate()` is a pure function so it can be unit-tested without AWS.
"""
from __future__ import annotations

import json
import logging
import os
import re
from datetime import datetime
from zoneinfo import ZoneInfo

log = logging.getLogger()
log.setLevel(logging.INFO)

TICKET_RE = re.compile(os.environ.get("TICKET_REGEX", r"^[A-Z][A-Z0-9]+-[0-9]+$"))
TZ = ZoneInfo(os.environ.get("BUSINESS_TZ", "America/New_York"))
START = int(os.environ.get("BUSINESS_START", "8"))
END = int(os.environ.get("BUSINESS_END", "19"))
MAX_SESSION = 3600


def _parse_time(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def is_business_hours(when: datetime) -> bool:
    local = when.astimezone(TZ)
    return local.weekday() < 5 and START <= local.hour < END


def evaluate(event: dict) -> list[dict]:
    d = event.get("detail", {})
    ident = d.get("userIdentity", {})
    name = d.get("eventName")
    findings: list[dict] = []

    if name == "AssumeRole":
        ticket = (d.get("requestParameters") or {}).get("sourceIdentity")
        mfa = ident.get("sessionContext", {}).get("attributes", {}).get("mfaAuthenticated")
        duration = (d.get("requestParameters") or {}).get("durationSeconds")
    else:
        ticket = ident.get("sourceIdentity")
        mfa = ident.get("sessionContext", {}).get("attributes", {}).get("mfaAuthenticated")
        duration = None

    def add(rule: str, severity: str, why: str):
        findings.append({
            "rule": rule,
            "severity": severity,
            "why": why,
            "event": name,
            "who": ident.get("arn"),
            "ticket": ticket,
            "time": d.get("eventTime"),
            "source_ip": d.get("sourceIPAddress"),
            "event_id": d.get("eventID"),
        })

    if not ticket or not TICKET_RE.match(ticket):
        add("NO_TICKET", "HIGH", f"SourceIdentity {ticket!r} is missing or not a ticket ID")
    if mfa != "true":
        add("NO_MFA", "HIGH", "caller did not authenticate with MFA")
    if d.get("eventTime") and not is_business_hours(_parse_time(d["eventTime"])):
        add("OFF_HOURS", "MEDIUM", f"event outside business hours ({START}:00-{END}:00 {TZ.key}, Mon-Fri)")
    if duration and int(duration) > MAX_SESSION:
        add("LONG_SESSION", "MEDIUM", f"requested {duration}s, limit is {MAX_SESSION}s")
    return findings


def lambda_handler(event, _context=None):
    findings = evaluate(event)
    if not findings:
        log.info(json.dumps({"result": "ok", "event": event.get("detail", {}).get("eventName")}))
        return {"findings": 0}

    for f in findings:
        log.warning(json.dumps(f))

    topic = os.environ.get("ALERT_TOPIC_ARN")
    if topic:
        import boto3  # imported lazily so unit tests do not need AWS config

        worst = "HIGH" if any(f["severity"] == "HIGH" for f in findings) else "MEDIUM"
        who = findings[0].get("who") or "unknown principal"
        boto3.client("sns").publish(
            TopicArn=topic,
            Subject=f"[{worst}] Elevated access anomaly: {who}"[:100],
            Message=json.dumps(findings, indent=2),
        )
    return {"findings": len(findings)}
```

</details>

**Checkpoint 2.** Run `python -m pytest -v` again; the tests that exercise these files must still pass. If a test fails, the failure message names the exact function and the expected value.

### Running the code directly

These modules have a command-line entry point. Run each with `--help` first to see its options (modules without argparse will simply run):

```bash
python -m cli.jit_elevate --help
```

### Environment variables this project reads

Set these in the same terminal before running the commands that need them. Never commit real values.

| Variable | Used in |
|---|---|
| `ALERT_TOPIC_ARN` | `lambda/session_evaluator/handler.py` |
| `BUSINESS_END` | `lambda/session_evaluator/handler.py` |
| `BUSINESS_START` | `lambda/session_evaluator/handler.py` |
| `BUSINESS_TZ` | `lambda/session_evaluator/handler.py` |
| `TICKET_REGEX` | `lambda/session_evaluator/handler.py` |

Windows PowerShell:

```powershell
$env:ALERT_TOPIC_ARN = "your-value-here"
$env:BUSINESS_END = "your-value-here"
$env:BUSINESS_START = "your-value-here"
$env:BUSINESS_TZ = "your-value-here"
$env:TICKET_REGEX = "your-value-here"
```
macOS / Linux:

```bash
export ALERT_TOPIC_ARN="your-value-here"
export BUSINESS_END="your-value-here"
export BUSINESS_START="your-value-here"
export BUSINESS_TZ="your-value-here"
export TICKET_REGEX="your-value-here"
```
### Commands and notes from the project documentation

These sections come from the project's own README and cover the project-specific commands in the order the author uses them.

**Deploy**

```bash
cd terraform
terraform init
terraform apply -var alert_email=secops@example.com
```

Then add engineers to the `jit-eligible` IAM group. They keep their normal read-only access and gain only the *ability to request* elevation.

**Use**

```bash
pip install boto3
python cli/jit_elevate.py \
  --role-arn arn:aws:iam::123456789012:role/jit-elevated-admin \
  --mfa-serial arn:aws:iam::123456789012:mfa/your.username \
  --ticket OPS-4821 \
  --mfa-code 123456 \
  --format env
```

`--format json` prints credentials in the `credential_process` shape so you can wire it into `~/.aws/config`.

**Test**

```bash
pip install -r tests/requirements.txt
pytest -q
```

## Deploy the infrastructure

> **Read this first.** The commands below create real AWS resources in your account, and some of them cost money while they exist. `terraform plan` is free and changes nothing, so always run it and read it before `apply`. When you finish experimenting run `terraform destroy` (see [Clean up](#clean-up)).

### Terraform root: `terraform`

Files: `detect.tf`, `outputs.tf`, `roles.tf`, `variables.tf`, `versions.tf`. Providers: aws.

**Variables you can set**

| Variable | Type | Default | Meaning |
|---|---|---|---|
| `region` | `string` | `"us-east-1"` | see the file |
| `alert_email` | `string` | `(required)` | Address subscribed to the security alert topic (must confirm the subscription). |
| `ticket_regex` | `string` | `"^[A-Z][A-Z0-9]+-[0-9]+$"` | Format of a valid ticket ID carried in SourceIdentity. |
| `business_tz` | `string` | `"America/New_York"` | see the file |
| `business_start_hour` | `number` | `8` | see the file |
| `business_end_hour` | `number` | `19` | see the file |

**Resources it creates and why each exists**

| Resource | Name | Purpose |
|---|---|---|
| `aws_sns_topic` | `alerts` | SNS topic for fan-out notifications |
| `aws_sns_topic_subscription` | `email` | Subscription that delivers a topic's messages |
| `aws_iam_role` | `evaluator` | IAM role that a service or user assumes |
| `aws_iam_role_policy` | `evaluator` | Inline permissions attached to a role |
| `aws_cloudwatch_log_group` | `evaluator` | CloudWatch log group |
| `aws_lambda_function` | `evaluator` | Lambda function |
| `aws_cloudwatch_event_rule` | `assume` | EventBridge rule that matches events or runs on a schedule |
| `aws_cloudwatch_event_rule` | `activity` | EventBridge rule that matches events or runs on a schedule |
| `aws_cloudwatch_event_target` | `assume` | Target (queue, function, bus) an EventBridge rule delivers to |
| `aws_cloudwatch_event_target` | `activity` | Target (queue, function, bus) an EventBridge rule delivers to |
| `aws_lambda_permission` | `assume` | Allows another service to invoke a function |
| `aws_lambda_permission` | `activity` | Allows another service to invoke a function |
| `aws_iam_role` | `elevated` | IAM role that a service or user assumes |
| `aws_iam_role_policy_attachment` | `elevated_admin` | Attaches a managed policy to a role |
| `aws_iam_group` | `eligible` | Supporting resource; see the file |
| `aws_iam_group_policy_attachment` | `eligible_readonly` | Supporting resource; see the file |
| `aws_iam_group_policy` | `request_elevation` | Supporting resource; see the file |

**Outputs printed after apply:** `elevated_role_arn`, `alert_topic_arn`, `eligible_group`

**Step 1. Move into the folder and download the providers**

```bash
cd terraform
terraform init
```
`init` downloads the provider plugins and prepares the working directory. It is safe to run repeatedly.

**Step 2. Format and validate** (catches typos and wrong argument names without touching AWS)

```bash
terraform fmt -check
terraform validate
```
You should see `Success! The configuration is valid.`

**Step 3. (Optional) override variables.** Create `terraform.tfvars` next to the `.tf` files. It is git-ignored, so values stay private:

```hcl
region = "us-east-1"
alert_email = "CHANGE_ME"
ticket_regex = "^[A-Z][A-Z0-9]+-[0-9]+$"
business_tz = "America/New_York"
business_start_hour = 8
business_end_hour = 19
```
**Step 4. Preview the changes**

```bash
terraform plan -out tfplan
```
Read the list. `+` means create, `~` update in place, `-` destroy. On a first run you should see only `+` lines. If you see anything you do not understand, stop and ask before continuing.

**Step 5. Apply exactly the plan you reviewed**

```bash
terraform apply tfplan
```
**Step 6. Confirm the result**

```bash
terraform output
terraform state list
```
<details>
<summary><code>terraform/detect.tf</code> (137 lines) &mdash; click to read the full file</summary>

```hcl
data "archive_file" "evaluator" {
  type        = "zip"
  source_dir  = "${path.module}/../lambda/session_evaluator"
  output_path = "${path.module}/.build/session_evaluator.zip"
  excludes    = ["__pycache__", "*.pyc"]
}

resource "aws_sns_topic" "alerts" {
  name = "jit-security-alerts"
}

resource "aws_sns_topic_subscription" "email" {
  topic_arn = aws_sns_topic.alerts.arn
  protocol  = "email"
  endpoint  = var.alert_email
}

data "aws_iam_policy_document" "lambda_trust" {
  statement {
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
  }
}

data "aws_iam_policy_document" "lambda_perms" {
  statement {
    actions   = ["sns:Publish"]
    resources = [aws_sns_topic.alerts.arn]
  }

  statement {
    actions   = ["logs:CreateLogStream", "logs:PutLogEvents"]
    resources = ["${aws_cloudwatch_log_group.evaluator.arn}:*"]
  }
}

resource "aws_iam_role" "evaluator" {
  name               = "jit-session-evaluator"
  assume_role_policy = data.aws_iam_policy_document.lambda_trust.json
}

resource "aws_iam_role_policy" "evaluator" {
  name   = "evaluator"
  role   = aws_iam_role.evaluator.id
  policy = data.aws_iam_policy_document.lambda_perms.json
}

resource "aws_cloudwatch_log_group" "evaluator" {
  name              = "/aws/lambda/jit-session-evaluator"
  retention_in_days = 90
}

resource "aws_lambda_function" "evaluator" {
  function_name    = "jit-session-evaluator"
  role             = aws_iam_role.evaluator.arn
  runtime          = "python3.12"
  handler          = "handler.lambda_handler"
  filename         = data.archive_file.evaluator.output_path
  source_code_hash = data.archive_file.evaluator.output_base64sha256
  timeout          = 10
  memory_size      = 128

  environment {
    variables = {
      ALERT_TOPIC_ARN = aws_sns_topic.alerts.arn
      TICKET_REGEX    = var.ticket_regex
      BUSINESS_TZ     = var.business_tz
      BUSINESS_START  = tostring(var.business_start_hour)
      BUSINESS_END    = tostring(var.business_end_hour)
      WATCHED_ROLE    = aws_iam_role.elevated.arn
    }
  }

  depends_on = [aws_cloudwatch_log_group.evaluator]
}

# ---------------------------------------------------------------- rules
resource "aws_cloudwatch_event_rule" "assume" {
  name        = "jit-assume-elevated"
  description = "AssumeRole calls against the elevated role"

  event_pattern = jsonencode({
    source        = ["aws.sts"]
    "detail-type" = ["AWS API Call via CloudTrail"]
    detail = {
      eventName         = ["AssumeRole"]
      requestParameters = { roleArn = [aws_iam_role.elevated.arn] }
    }
  })
}

resource "aws_cloudwatch_event_rule" "activity" {
  name        = "jit-elevated-activity"
  description = "API calls made by sessions of the elevated role"

  event_pattern = jsonencode({
    "detail-type" = ["AWS API Call via CloudTrail"]
    detail = {
      userIdentity = {
        type = ["AssumedRole"]
        sessionContext = {
          sessionIssuer = { arn = [aws_iam_role.elevated.arn] }
        }
      }
    }
  })
}

resource "aws_cloudwatch_event_target" "assume" {
  rule = aws_cloudwatch_event_rule.assume.name
  arn  = aws_lambda_function.evaluator.arn
}

resource "aws_cloudwatch_event_target" "activity" {
  rule = aws_cloudwatch_event_rule.activity.name
  arn  = aws_lambda_function.evaluator.arn
}

resource "aws_lambda_permission" "assume" {
  statement_id  = "AllowAssumeRule"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.evaluator.function_name
  principal     = "events.amazonaws.com"
  source_arn    = aws_cloudwatch_event_rule.assume.arn
}

resource "aws_lambda_permission" "activity" {
  statement_id  = "AllowActivityRule"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.evaluator.function_name
  principal     = "events.amazonaws.com"
  source_arn    = aws_cloudwatch_event_rule.activity.arn
}
```

</details>

<details>
<summary><code>terraform/outputs.tf</code> (11 lines) &mdash; click to read the full file</summary>

```hcl
output "elevated_role_arn" {
  value = aws_iam_role.elevated.arn
}

output "alert_topic_arn" {
  value = aws_sns_topic.alerts.arn
}

output "eligible_group" {
  value = aws_iam_group.eligible.name
}
```

</details>

<details>
<summary><code>terraform/roles.tf</code> (82 lines) &mdash; click to read the full file</summary>

```hcl
data "aws_caller_identity" "current" {}

locals {
  account_id = data.aws_caller_identity.current.account_id
  # Same pattern as var.ticket_regex but in IAM StringLike syntax (no regex support in IAM).
  ticket_like = "*-*"
}

# ------------------------------------------------------------- elevated role
data "aws_iam_policy_document" "elevated_trust" {
  statement {
    sid     = "AssumeOnlyWithMfaAndTicket"
    actions = ["sts:AssumeRole", "sts:SetSourceIdentity"]

    principals {
      type        = "AWS"
      identifiers = ["arn:aws:iam::${local.account_id}:root"]
    }

    condition {
      test     = "Bool"
      variable = "aws:MultiFactorAuthPresent"
      values   = ["true"]
    }

    condition {
      test     = "StringLike"
      variable = "sts:SourceIdentity"
      values   = [local.ticket_like]
    }

    # Only members of the jit-eligible group can pass the identity-side check below; this
    # additionally refuses any principal that is itself an assumed-role session.
    condition {
      test     = "StringLike"
      variable = "aws:PrincipalArn"
      values   = ["arn:aws:iam::${local.account_id}:user/*"]
    }
  }
}

resource "aws_iam_role" "elevated" {
  name                 = "jit-elevated-admin"
  description          = "Time-boxed administrator. Assume with MFA + SourceIdentity=<ticket>."
  assume_role_policy   = data.aws_iam_policy_document.elevated_trust.json
  max_session_duration = 3600
}

resource "aws_iam_role_policy_attachment" "elevated_admin" {
  role       = aws_iam_role.elevated.name
  policy_arn = "arn:aws:iam::aws:policy/AdministratorAccess"
}

# ------------------------------------------------------------- eligibility
resource "aws_iam_group" "eligible" {
  name = "jit-eligible"
}

resource "aws_iam_group_policy_attachment" "eligible_readonly" {
  group      = aws_iam_group.eligible.name
  policy_arn = "arn:aws:iam::aws:policy/ReadOnlyAccess"
}

data "aws_iam_policy_document" "request_elevation" {
  statement {
    sid       = "RequestElevationWithMfa"
    actions   = ["sts:AssumeRole", "sts:SetSourceIdentity"]
    resources = [aws_iam_role.elevated.arn]

    condition {
      test     = "Bool"
      variable = "aws:MultiFactorAuthPresent"
      values   = ["true"]
    }
  }
}

resource "aws_iam_group_policy" "request_elevation" {
  name   = "request-elevation"
  group  = aws_iam_group.eligible.name
  policy = data.aws_iam_policy_document.request_elevation.json
}
```

</details>

<details>
<summary><code>terraform/variables.tf</code> (30 lines) &mdash; click to read the full file</summary>

```hcl
variable "region" {
  type    = string
  default = "us-east-1"
}

variable "alert_email" {
  type        = string
  description = "Address subscribed to the security alert topic (must confirm the subscription)."
}

variable "ticket_regex" {
  type        = string
  default     = "^[A-Z][A-Z0-9]+-[0-9]+$"
  description = "Format of a valid ticket ID carried in SourceIdentity."
}

variable "business_tz" {
  type    = string
  default = "America/New_York"
}

variable "business_start_hour" {
  type    = number
  default = 8
}

variable "business_end_hour" {
  type    = number
  default = 19
}
```

</details>

<details>
<summary><code>terraform/versions.tf</code> (25 lines) &mdash; click to read the full file</summary>

```hcl
terraform {
  required_version = ">= 1.6.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.60"
    }
    archive = {
      source  = "hashicorp/archive"
      version = "~> 2.4"
    }
  }
}

provider "aws" {
  region = var.region

  default_tags {
    tags = {
      ManagedBy = "terraform"
      Stack     = "PAM-Just-in-Time-Elevation"
    }
  }
}
```

</details>

## Verify it works

The tests are the executable specification of the behaviour. Run them all, then one file or one test while you work:

```bash
python -m pytest -v
python -m pytest tests/ -k <word-in-test-name> -v
```
| Test file | Test | What it proves |
|---|---|---|
| `tests/test_evaluator.py` | `test_compliant_session_has_no_findings` | Compliant session has no findings. |
| `tests/test_evaluator.py` | `test_missing_ticket_is_high` | Missing ticket is high. |
| `tests/test_evaluator.py` | `test_malformed_ticket_rejected` | Malformed ticket rejected. |
| `tests/test_evaluator.py` | `test_no_mfa_is_high` | No mfa is high. |
| `tests/test_evaluator.py` | `test_saturday_is_off_hours` | Saturday is off hours. |
| `tests/test_evaluator.py` | `test_weekday_night_is_off_hours` | Weekday night is off hours. |
| `tests/test_evaluator.py` | `test_boundaries_of_business_day` | Boundaries of business day. |
| `tests/test_evaluator.py` | `test_long_session_flagged` | Long session flagged. |
| `tests/test_evaluator.py` | `test_activity_uses_source_identity_from_session` | Activity uses source identity from session. |
| `tests/test_evaluator.py` | `test_multiple_findings_accumulate` | Multiple findings accumulate. |
| `tests/test_evaluator.py` | `test_handler_without_topic_does_not_call_sns` | Handler without topic does not call sns. |

To see that a test genuinely protects behaviour, break the code on purpose (for example change a threshold constant), run the tests, watch the matching test fail with a clear message, then undo the change.

## How the CI pipeline protects you

`.github/workflows/ci.yml` runs automatically on every push and pull request on GitHub, so nobody can merge code that breaks the checks. Its steps, in order:


Open the **Actions** tab of your fork to watch it run. A red cross means a step failed; click it to read the log, fix the cause locally with the same command, and push again.

<details>
<summary><code>.github/workflows/ci.yml</code> (32 lines) &mdash; click to read the full file</summary>

```yaml
name: ci

on:
  pull_request:
  push:
    branches: [main]

permissions:
  contents: read

jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: pip install -r tests/requirements.txt
      - run: pytest -q
      - run: python -m py_compile cli/jit_elevate.py

  terraform:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: hashicorp/setup-terraform@v3
        with:
          terraform_version: 1.9.5
      - run: terraform -chdir=terraform fmt -check -recursive
      - run: terraform -chdir=terraform init -backend=false
      - run: terraform -chdir=terraform validate
```

</details>

## Make it your own

Follow this checklist to turn the project into your own, not a copy of mine:

1. **Fork or copy.** Click *Fork* on GitHub (or `git clone` then delete `.git` and run `git init`) so history starts clean.
2. **Rename identifiers.** Search for the project's resource and package names and replace them with yours: `git grep -n "<old-name>"`.
3. **Set your own values.** Put your region, domain names and sizing in `terraform.tfvars`; nothing account-specific is committed. Never commit state files or credentials.
4. **Change one resource at a time.** Edit a `.tf` file, run `terraform plan`, read the diff, apply, and commit. Small steps are easy to roll back.
5. **Keep the tests green.** They are your safety net when you change thresholds, schemas or rules.
6. **Update the diagram** in `docs/architecture.svg` and the notes in `docs/architecture.md` whenever the design changes, so the documentation stays true.
7. **Never commit secrets or account IDs.** Use environment variables or a secret manager; `.gitignore` already excludes common secret files.

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| `python` is not recognized | Python not on PATH | Reinstall and tick *Add python.exe to PATH*; or use `py` on Windows |
| `ModuleNotFoundError` when running tests | Virtual environment not active or dependencies not installed | Activate `.venv`, then re-run the install command |
| PowerShell: *running scripts is disabled* | Execution policy | `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` |
| `pytest` collects 0 tests | Wrong directory | Run it from the repository root, where `conftest.py` lives |
| `Error: No valid credential sources found` | AWS credentials missing or expired | `aws sso login` or `aws configure`, then `aws sts get-caller-identity` |
| `AccessDenied` during apply | The IAM identity lacks permission | Attach the permissions the failing service needs; the message names the action |
| `BucketAlreadyExists` / name taken | S3 and some other names are global | Add a unique suffix variable to the name |
| `Error acquiring the state lock` | A previous run was interrupted | Confirm nobody else is running, then `terraform force-unlock <ID>` |
| Plan wants to destroy something unexpectedly | Resource renamed or moved | Use `terraform state mv` or a `moved` block instead of recreating |
| Provider download fails (`PROTOCOL_ERROR`, timeout) | Flaky network | Re-run `terraform init`; set `TF_PLUGIN_CACHE_DIR` to cache providers |

## Clean up

Destroy cloud resources as soon as you finish so they stop costing money:

```bash
terraform destroy
```
Review the list, type `yes`, and wait. Afterwards check the AWS console (or `terraform state list`, which should be empty). Some resources such as KMS keys are scheduled for deletion after a waiting period; that is normal.

Leave the Python environment with `deactivate` and delete the `.venv` folder when you no longer need it.

## Further reading

- [Terraform AWS provider docs](https://registry.terraform.io/providers/hashicorp/aws/latest/docs)
- [pytest documentation](https://docs.pytest.org/)
- [AWS documentation](https://docs.aws.amazon.com/)
- [GitHub Actions documentation](https://docs.github.com/actions)

- Architecture write-up for this repo: [architecture.md](architecture.md)

