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
