import handler


def assume_event(ticket="OPS-4821", mfa="true", when="2026-12-16T15:00:00Z", duration=3600):
    return {
        "detail": {
            "eventName": "AssumeRole",
            "eventTime": when,
            "eventID": "abc",
            "sourceIPAddress": "203.0.113.5",
            "userIdentity": {
                "type": "IAMUser",
                "arn": "arn:aws:iam::123456789012:user/dana",
                "sessionContext": {"attributes": {"mfaAuthenticated": mfa}},
            },
            "requestParameters": {
                "roleArn": "arn:aws:iam::123456789012:role/jit-elevated-admin",
                "sourceIdentity": ticket,
                "durationSeconds": duration,
            },
        }
    }


def activity_event(source_identity="OPS-4821", when="2026-12-16T15:00:00Z"):
    return {
        "detail": {
            "eventName": "PutRolePolicy",
            "eventTime": when,
            "userIdentity": {
                "type": "AssumedRole",
                "arn": "arn:aws:sts::123456789012:assumed-role/jit-elevated-admin/ops-4821",
                "sourceIdentity": source_identity,
                "sessionContext": {"attributes": {"mfaAuthenticated": "true"}},
            },
        }
    }


def rules(findings):
    return {f["rule"] for f in findings}


def test_compliant_session_has_no_findings():
    # Wed 2026-12-16 10:00 America/New_York
    assert handler.evaluate(assume_event()) == []


def test_missing_ticket_is_high():
    f = handler.evaluate(assume_event(ticket=None))
    assert rules(f) == {"NO_TICKET"}
    assert f[0]["severity"] == "HIGH"


def test_malformed_ticket_rejected():
    assert "NO_TICKET" in rules(handler.evaluate(assume_event(ticket="just-because")))


def test_no_mfa_is_high():
    assert "NO_MFA" in rules(handler.evaluate(assume_event(mfa="false")))


def test_saturday_is_off_hours():
    # Sat 2026-12-19 10:00 New York
    f = handler.evaluate(assume_event(when="2026-12-19T15:00:00Z"))
    assert rules(f) == {"OFF_HOURS"}
    assert f[0]["severity"] == "MEDIUM"


def test_weekday_night_is_off_hours():
    # Wed 2026-12-16 23:30 New York == 04:30Z next day
    assert "OFF_HOURS" in rules(handler.evaluate(assume_event(when="2026-12-17T04:30:00Z")))


def test_boundaries_of_business_day():
    assert handler.is_business_hours(handler._parse_time("2026-12-16T13:00:00Z"))  # 08:00 local
    assert not handler.is_business_hours(handler._parse_time("2026-12-16T12:59:00Z"))  # 07:59 local
    assert not handler.is_business_hours(handler._parse_time("2026-12-17T00:00:00Z"))  # 19:00 local


def test_long_session_flagged():
    assert "LONG_SESSION" in rules(handler.evaluate(assume_event(duration=7200)))


def test_activity_uses_source_identity_from_session():
    assert handler.evaluate(activity_event()) == []
    assert "NO_TICKET" in rules(handler.evaluate(activity_event(source_identity=None)))


def test_multiple_findings_accumulate():
    f = handler.evaluate(assume_event(ticket=None, mfa="false", when="2026-12-19T15:00:00Z"))
    assert rules(f) == {"NO_TICKET", "NO_MFA", "OFF_HOURS"}


def test_handler_without_topic_does_not_call_sns(monkeypatch):
    monkeypatch.delenv("ALERT_TOPIC_ARN", raising=False)
    assert handler.lambda_handler(assume_event(ticket=None)) == {"findings": 1}
