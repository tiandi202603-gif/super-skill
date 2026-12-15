"""Append audited synthetic runs to the public evidence bundle."""

import argparse
import json
from pathlib import Path
import re


EVIDENCE = Path(__file__).with_name("observed-project-retests.json")
SESSION = re.compile(r"\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b")
PATH = re.compile(r"/(?:Users/[^/\s]+|(?:private/var|var)/folders|private/tmp/super-skill-)[^\s\"'<>]*")


def redact(value, sessions):
    if isinstance(value, dict):
        return {key: redact(item, sessions) for key, item in value.items()}
    if isinstance(value, list):
        return [redact(item, sessions) for item in value]
    if not isinstance(value, str):
        return value
    value = PATH.sub("<local-path>", value).replace("/private<eval>", "<eval>")
    return SESSION.sub(lambda match: sessions.setdefault(match[0], f"isolated-session-{len(sessions) + 1}"), value)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name")
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    current = json.loads(EVIDENCE.read_text(encoding="utf-8"))
    if args.name in current:
        parser.error("the named observation already exists")
    event = json.loads(args.report.read_text(encoding="utf-8"))
    current[args.name] = redact(event, {})
    EVIDENCE.write_text(json.dumps(current, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
