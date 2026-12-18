# Architecture

![Architecture](architecture.svg)

## Prevention vs detection

| Layer | Mechanism | Fails closed? |
|---|---|---|
| Who may request | `jit-eligible` group policy: `sts:AssumeRole` + `sts:SetSourceIdentity` on one role ARN, MFA required | Yes |
| What the request must contain | Role trust policy: `aws:MultiFactorAuthPresent=true`, `sts:SourceIdentity` matches ticket pattern | Yes |
| How long | `MaxSessionDuration=3600` on the role | Yes |
| Was it reasonable | Evaluator Lambda: hours, ticket, MFA, duration | No (alerts) |

## Why SourceIdentity and not session tags

`SourceIdentity` is set once at the first `AssumeRole` and cannot be changed by the session, including when it chains into another role. It appears in CloudTrail as `userIdentity.sourceIdentity`, which gives the audit trail a stable key linking every action back to the approving ticket.

## Event shapes the evaluator handles

- **AssumeRole**: caller is the human (IAM user or federated identity). Ticket is in `requestParameters.sourceIdentity`. MFA state is `userIdentity.sessionContext.attributes.mfaAuthenticated`.
- **Activity inside the session**: `userIdentity.type == "AssumedRole"`, issuer is the elevated role, ticket is `userIdentity.sourceIdentity`.

## Cost and volume

Management-event delivery to EventBridge is free. The activity rule is the busy one; it is filtered to the elevated role's issuer, so volume is proportional to elevated sessions only.
