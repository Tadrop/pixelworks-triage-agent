"""One-shot CLI demo — pipe a JSON payload through the pipeline.

Examples::

    python main.py --demo
    echo '{"channel":"webhook","sender":"hi@acmecoffee.com","subject":"hi","body":"site down"}' | python main.py

The script is intentionally Windows- and POSIX-friendly: no shell tricks.
"""

from __future__ import annotations

import argparse
import json
import sys
import time

from src.intake.base import new_request_id
from src.logging_setup import configure_logging
from src.models import IncomingRequest
from src.pipeline import process_request

DEMOS = [
    {
        "channel": "webhook",
        "sender": "hello@acmecoffee.com",
        "subject": "Hours wrong on contact page",
        "body": "Hi team — could you update the hours on our contact page to 8am–6pm Mon-Fri? We changed our schedule last week.",
    },
    {
        "channel": "gmail",
        "sender": "ops@vinylvault.shop",
        "subject": "Site is down — checkout broken",
        "body": "Our checkout is returning a 500 error sitewide. Customers can't pay. This is an emergency, please help asap.",
    },
    {
        "channel": "webhook",
        "sender": "owner@blueharbor.co",
        "subject": "Something's off",
        "body": "the site is broken",
    },
]


def _build_request(payload: dict) -> IncomingRequest:
    return IncomingRequest(
        id=new_request_id(payload.get("channel", "cli")[:3]),
        channel=payload["channel"],
        sender=payload["sender"],
        subject=payload.get("subject"),
        body=payload["body"],
        raw_metadata=payload.get("raw_metadata", {}),
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--demo", action="store_true", help="Run three built-in demo requests.")
    args = parser.parse_args()

    configure_logging()

    if args.demo:
        payloads = DEMOS
    else:
        raw = sys.stdin.read().strip()
        if not raw:
            parser.print_help()
            return 2
        payloads = [json.loads(raw)]

    for payload in payloads:
        req = _build_request(payload)
        print(f"\n===== request {req.id} =====")
        result = process_request(req)
        print(json.dumps(result.model_dump(mode="json"), indent=2, default=str))

    # Give the emergency thread a beat to flush its log line before exiting.
    time.sleep(0.1)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
