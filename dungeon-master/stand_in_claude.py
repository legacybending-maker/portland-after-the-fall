"""Pretends to be Claude Code for the tests, and reports back what it was given."""

import json
import os
import sys

prompt = sys.stdin.buffer.read().decode("utf-8")
arguments = sys.argv[1:]
if prompt == "LIMIT":
    reply = {"is_error": True, "subtype": "success", "result": "You've hit your limit"}
else:
    heard = {
        "prompt": prompt,
        "paid_key": "ANTHROPIC_API_KEY" in os.environ,
        "tools": arguments[arguments.index("--tools") + 1],
        "schema": json.loads(arguments[arguments.index("--json-schema") + 1]),
    }
    reply = {"is_error": False, "result": "", "structured_output": {"answer": json.dumps(heard)}}
sys.stdout.buffer.write(json.dumps(reply, ensure_ascii=False).encode("utf-8"))
