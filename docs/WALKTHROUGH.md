# Hands-on walkthrough: just-in-time privileged access on AWS

Standing admin rights are a permanent target. This project replaces them with **time-boxed elevation**: an engineer proves who they are with MFA, names a ticket, receives credentials that expire in at most an hour, and every elevated action is watched by an evaluator that raises an alert if the session breaks the rules. You will read each layer, try the CLI, test the evaluator offline, and deploy the detection stack.

Time: about 2 hours. You need an AWS **lab** account (never production), Terraform 1.5+, Python 3.11+, the AWS CLI, and a virtual MFA app on your phone for the IAM user you test with.

> Verification status: the tests for the evaluator need the `zoneinfo` timezone database. On Windows install it once with `pip install tzdata`. The Terraform has been validated but not applied by the author.

---

## The four layers (what protects what)

| Layer | File | Question it answers |
|---|---|---|
| 1. Who may ask? | `terraform/roles.tf` | Only an MFA-authenticated principal that supplies a `SourceIdentity` (the ticket) can assume the elevated role |
| 2. How do they ask? | `cli/jit_elevate.py` | Validates the ticket and duration locally, calls STS with the MFA code, prints credentials |
| 3. How long does it last? | role `max_session_duration` and the CLI's 900 to 3600 s limit | Credentials expire on their own, nobody has to remember to revoke |
| 4. Did they behave? | `lambda/session_evaluator/handler.py`, `terraform/detect.tf` | CloudTrail events from elevated sessions are checked and alerts sent |

---

## Step 1. Set up Python and run the offline tests

```powershell
git clone https://github.com/Maarioon/PAM-Just-in-Time-Elevation.git
cd PAM-Just-in-Time-Elevation
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install boto3 pytest tzdata
pytest -q
```

`evaluate()` in the Lambda handler is a **pure function**: it takes an event dict and returns a list of findings with no AWS calls. That is deliberate. Detection logic you cannot unit-test is detection logic you cannot trust.

---

## Step 2. Read the trust policy (the gate)

Open `terraform/roles.tf`. The role `elevated` has a trust statement with `sts:AssumeRole` **and** `sts:SetSourceIdentity`, and these conditions:

- `aws:MultiFactorAuthPresent = true`: the caller's session was created with MFA. A leaked access key without MFA cannot assume the role.
- A condition on `sts:SourceIdentity` using `StringLike` with `*-*`. IAM conditions have no regex, so this is a coarse shape check ("something dash something"); the exact ticket pattern is enforced by the CLI and by the evaluator's `TICKET_REGEX`. Defence in depth: the cheap check in IAM, the precise check in code.
- `aws:PrincipalArn` must match `arn:aws:iam::<account>:user/*`: only real IAM **users** may elevate, never another assumed-role session. That stops chaining one role into another to extend or hide access.
- The principal is the account root *ARN*, which means "any principal in this account that is **also** allowed by its own identity policy". The group `jit-eligible` carries that permission (`aws_iam_group_policy.request_elevation`: `sts:AssumeRole` and `sts:SetSourceIdentity` on this role only, and only with MFA). Removing a person from the group removes their ability to elevate, with no change to the role.
- The role `jit-elevated-admin` has `max_session_duration = 3600` and the AWS-managed `AdministratorAccess` policy. The standing access of group members is only `ReadOnlyAccess`: the dangerous permission exists only inside the one-hour session.

`SourceIdentity` is the key idea: once set at assume-role time it **cannot be changed** for the rest of the session chain and appears in every CloudTrail event the session produces. That ties every elevated API call to a ticket number.

---

## Step 3. Read the CLI

`cli/jit_elevate.py` does four things in order:

1. `TICKET_RE = ^[A-Z][A-Z0-9]+-[0-9]+$` accepts `OPS-4821` and rejects `ops-1` or `4821`. Exit code `2` on a bad ticket.
2. The duration must be between 900 and 3600 seconds (STS minimum and the project's maximum). Exit code `2` otherwise.
3. `sts.assume_role(RoleArn, RoleSessionName=<ticket lowercased>, DurationSeconds, SerialNumber, TokenCode, SourceIdentity=<ticket>)`.
4. Prints credentials as shell `export` lines (default) or as JSON in the AWS **credential_process** format (`--format json`). The expiry is printed to stderr so it does not pollute the lines you `eval`.

You can test the input checks without AWS credentials:

```powershell
python cli/jit_elevate.py --role-arn arn:aws:iam::111111111111:role/x --mfa-serial arn:aws:iam::111111111111:mfa/me --mfa-code 123456 --ticket oops
```

It prints `ticket 'oops' does not look like a ticket ID (expected e.g. OPS-4821)` and exits with 2, before any network call.

---

## Step 4. Read the evaluator and predict its output

`evaluate(event)` inspects one CloudTrail event delivered through EventBridge and applies four rules:

| Rule | Severity | Triggers when |
|---|---|---|
| `NO_TICKET` | HIGH | `sourceIdentity` is missing or does not match `TICKET_REGEX` |
| `NO_MFA` | HIGH | `sessionContext.attributes.mfaAuthenticated` is not `"true"` |
| `OFF_HOURS` | MEDIUM | event time is outside `BUSINESS_START` to `BUSINESS_END` (default 8 to 19) in `BUSINESS_TZ` (default `America/New_York`), or on a weekend |
| `LONG_SESSION` | MEDIUM | `AssumeRole` requested more than 3600 seconds |

**Exercise (predict, then check).** Build this event in a Python shell:

```python
from lambda.session_evaluator.handler import evaluate  # use importlib if 'lambda' keyword complains
event = {"detail": {"eventName": "AssumeRole", "eventTime": "2025-03-08T03:15:00Z",
         "userIdentity": {"arn": "arn:aws:sts::1:assumed-role/x/me",
                          "sessionContext": {"attributes": {"mfaAuthenticated": "false"}}},
         "requestParameters": {"durationSeconds": 7200}}}
```

Predicted findings (from reading the code): `NO_TICKET` (no sourceIdentity), `NO_MFA`, `OFF_HOURS` (03:15 UTC on a Saturday is outside the window in New York), and `LONG_SESSION`. Run it to confirm. (Because `lambda` is a Python keyword, import with `importlib.import_module("lambda.session_evaluator.handler")` or add the folder to `sys.path` and `import handler`.)

`lambda_handler` wraps `evaluate`: no findings means one log line and `{"findings": 0}`; otherwise each finding is logged as a warning and, if `ALERT_TOPIC_ARN` is set, one SNS message is published whose severity is `HIGH` if any finding is HIGH. `boto3` is imported lazily so unit tests need no AWS configuration.

---

## Step 5. Read how detection is wired

`terraform/detect.tf` builds the pipeline:

1. `archive_file` zips the handler; `aws_lambda_function.evaluator` (Python 3.12, 10 s, 128 MB) gets the thresholds as environment variables from Terraform variables, so policy changes are Terraform changes, reviewed in Git.
2. Two **EventBridge rules** feed it from CloudTrail: `jit-assume-elevated` matches `AssumeRole` calls whose `roleArn` is the elevated role; `jit-elevated-activity` matches API calls made by `AssumedRole` sessions of that role.
3. `aws_sns_topic.alerts` with an email subscription (`var.alert_email`). You must click the confirmation email AWS sends.
4. The Lambda's own role may only publish to that topic and write its log stream; the log group keeps logs 90 days.

CloudTrail must be enabled in the account (a management-events trail is enough) or EventBridge receives nothing.

---

## Step 6. Deploy to your lab account

```powershell
cd terraform
terraform init
terraform validate
terraform plan -var alert_email=you@example.com -out tfplan
aws sts get-caller-identity
terraform apply tfplan
terraform output
```

Confirm the SNS subscription from your inbox. Outputs: `elevated_role_arn`, `alert_topic_arn`, `eligible_group`.

Add your lab IAM user to the `eligible_group` output's group, and make sure it has a virtual MFA device.

---

## Step 7. Use it end to end

```powershell
# 1. get an MFA code from your authenticator app, then:
python cli/jit_elevate.py `
  --role-arn <elevated_role_arn> `
  --mfa-serial arn:aws:iam::<account>:mfa/<your-user> `
  --mfa-code 123456 --ticket OPS-4821 --duration 900 --format json
```

Use `--format json` with a profile entry `credential_process = python /path/cli/jit_elevate.py ...` so tools fetch fresh credentials themselves. Make an API call with the credentials, then check **CloudTrail event history**: the event shows `sourceIdentity: OPS-4821`. A call outside business hours should produce an `OFF_HOURS` alert email within a couple of minutes.

Negative tests worth doing: try without MFA (STS denies, the CLI never gets credentials), try a ticket like `abc` (rejected locally), and try `--duration 7200` (rejected locally).

---

## Step 8. Clean up

```powershell
terraform destroy -var alert_email=you@example.com
```

## What to change for your own organisation

- `var.ticket_regex` and `ticket_like` to match your ticket system.
- `business_tz`, `business_start_hour`, `business_end_hour`.
- Replace the email subscription with Slack or PagerDuty by subscribing a Lambda or HTTPS endpoint to the topic.
- Add a rule per sensitive action (for example `iam:CreateUser` from an elevated session always HIGH).
