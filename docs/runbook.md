# Runbook: handling a JIT alert

| Alert | First check | Escalate when |
|---|---|---|
| `NO_TICKET` | Who is `userIdentity.arn`? Was there a ticket under a different key? | No ticket can be produced within 15 min |
| `NO_MFA` | Should be impossible given the trust policy. Treat as a control failure. | Always page security |
| `OFF_HOURS` | Is the person on call? Check the rota. | Person is not on call and no incident is open |
| `LONG_SESSION` | Check CLI version; someone may have bypassed it | Repeated by the same user |

## Pulling the session's activity

```bash
aws cloudtrail lookup-events \
  --lookup-attributes AttributeKey=Username,AttributeValue=<session-name> \
  --max-results 50
```

or in Athena, filter on `useridentity.sourceidentity = 'OPS-4821'`.

## Ending a session early

Sessions cannot be individually revoked, but you can invalidate every session issued before now by attaching an inline policy to the role that denies all actions when `aws:TokenIssueTime` is earlier than the current time:

```bash
aws iam put-role-policy --role-name jit-elevated-admin --policy-name revoke-older-sessions \
  --policy-document '{"Version":"2012-10-17","Statement":[{"Effect":"Deny","Action":"*","Resource":"*","Condition":{"DateLessThan":{"aws:TokenIssueTime":"2026-01-01T00:00:00Z"}}}]}'
```

Remove it afterwards, or new sessions will be unaffected anyway because their issue time is later.
