# PAM-Just-in-Time-Elevation

> **New here? Start with the [step-by-step guide](docs/STEP-BY-STEP.md)** and the **[hands-on walkthrough](docs/WALKTHROUGH.md).** The guide walks through prerequisites, setup, building each component, deploying, verifying, troubleshooting and adapting the project to your own.

No standing administrators. Engineers sign in with a read-only operator identity and **elevate for up to one hour** when they have a reason, with MFA and a ticket ID. Every elevation, and every API call made inside an elevated session, is evaluated in near real time and alerts when it looks wrong.

![Architecture](docs/architecture.svg)

## How elevation works

1. The engineer runs `jit-elevate --ticket OPS-4821 --mfa-code 123456`.
2. The CLI calls `sts:AssumeRole` on `jit-elevated-admin` with `DurationSeconds=3600`, the MFA serial and token, and `SourceIdentity=OPS-4821`.
3. The role's trust policy only allows the call when MFA is present **and** a `SourceIdentity` matching the ticket pattern is supplied. `SourceIdentity` is immutable for the session and propagates into every CloudTrail event the session produces, even through role chaining.
4. Credentials expire after an hour. There is nothing to revoke afterwards.

## Detection

CloudTrail management events reach EventBridge. Two rules forward events to the `session-evaluator` Lambda:

| Rule | Matches |
|---|---|
| `jit-assume-elevated` | `sts:AssumeRole` where `requestParameters.roleArn` is an elevated role |
| `jit-elevated-activity` | Any API call whose caller is a session of an elevated role |

The evaluator emits findings and publishes them to an SNS topic (subscribe email, a chat integration or a ticketing webhook):

| Finding | Severity | Condition |
|---|---|---|
| `NO_TICKET` | HIGH | `SourceIdentity` missing or not matching `TICKET_REGEX` |
| `NO_MFA` | HIGH | Caller did not authenticate with MFA |
| `OFF_HOURS` | MEDIUM | Event time outside business hours (default 08:00-19:00 Mon-Fri, `BUSINESS_TZ`) |
| `LONG_SESSION` | MEDIUM | Requested duration above 3600 s |

Compliant sessions are logged as `INFO` and do not page anyone.

## Layout

```
terraform/           roles, groups, EventBridge rules, Lambda, SNS
lambda/session_evaluator/   the detection logic (pure function + thin handler)
cli/jit_elevate.py   engineer-facing elevation helper
tests/               unit tests for the evaluator
docs/                runbook and architecture
```

## Deploy

```bash
cd terraform
terraform init
terraform apply -var alert_email=secops@example.com
```

Then add engineers to the `jit-eligible` IAM group. They keep their normal read-only access and gain only the *ability to request* elevation.

## Use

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

## Test

```bash
pip install -r tests/requirements.txt
pytest -q
```

## Operational notes

- The Lambda never blocks anything; **prevention** is the trust policy, **detection** is this pipeline. If you need hard stops (for example, deny elevation without an open ticket), put an approval step in front of the role (Identity Center permission set with approval, or an API that calls `AssumeRole` on the engineer's behalf).
- Break-glass: keep one sealed, MFA-protected root-adjacent role outside this workflow, alarmed on any use.
- Retention: keep the CloudTrail trail with log file validation enabled and an S3 object lock. EventBridge is for speed, the trail is the evidence.
