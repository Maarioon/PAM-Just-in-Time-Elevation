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
