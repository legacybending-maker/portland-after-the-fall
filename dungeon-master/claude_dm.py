"""Asks Claude for the next scene through the Claude Code program on this computer.

Claude Code is signed in with the owner's own Claude plan. This program never
sees or stores that sign-in. Claude gets no tools here, so nothing typed in
Discord can make it touch a file or run a command.
"""

import json
import os
import shutil
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
TIMEOUT_SECONDS = 600
# With any of these set, Claude Code could bill a paid account instead of the plan.
PAID_ACCOUNT_SETTINGS = (
    "ANTHROPIC_API_KEY",
    "ANTHROPIC_AUTH_TOKEN",
    "ANTHROPIC_BASE_URL",
    "CLAUDE_CODE_USE_BEDROCK",
    "CLAUDE_CODE_USE_VERTEX",
    "CLAUDE_CODE_USE_FOUNDRY",
)


def _object(**properties):
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


def _list(**properties):
    return {"type": "array", "items": _object(**properties)}


TEXT = {"type": "string"}
SCENE_SCHEMA = _object(
    scene=TEXT,
    recap=TEXT,
    background=_list(character=TEXT, event=TEXT),
    party=_list(character=TEXT, status=TEXT),
    stat_changes=_list(character=TEXT, stat=TEXT, change={"type": "integer"}, why=TEXT),
    pack_changes=_list(character=TEXT, item=TEXT, note=TEXT, carried={"type": "boolean"}, why=TEXT),
    journal=_list(character=TEXT, title=TEXT, text=TEXT),
    maps=_list(
        name=TEXT,
        same_place={"type": "boolean"},
        feet={"type": "integer"},
        ground={"type": "array", "items": TEXT},
        details=_list(
            ground=TEXT, x={"type": "integer"}, y={"type": "integer"}, w={"type": "integer"}, h={"type": "integer"},
        ),
        gone={"type": "array", "items": TEXT},
        things=_list(
            kind={"type": "string", "enum": ["character", "person", "place", "exit", "hazard"]}, name=TEXT, icon=TEXT,
            x={"type": "integer"}, y={"type": "integer"}, w={"type": "integer"}, h={"type": "integer"},
        ),
    ),
    facts_add=_list(
        label={"type": "string", "enum": ["established", "rumor", "theory"]}, text=TEXT
    ),
    facts_retire={"type": "array", "items": {"type": "integer"}},
    secret_notes=TEXT,
    big_moment={"type": "boolean"},
    roll_for=_list(character=TEXT, reason=TEXT),
    chapter={"type": "integer"},
    pictures=_list(
        kind={"type": "string", "enum": ["character", "place", "scene"]}, name=TEXT, looks=TEXT
    ),
    record=_list(
        kind={"type": "string", "enum": ["choice", "character", "person", "thread"]}, text=TEXT
    ),
    chapter_title=TEXT,
    chapter_story=TEXT,
    places_found=_list(name=TEXT, about=TEXT, lat={"type": "number"}, lon={"type": "number"}),
)
ANSWER_SCHEMA = _object(answer=TEXT)
MAP_SCHEMA = _object(maps=SCENE_SCHEMA["properties"]["maps"])
PORTRAIT_SCHEMA = _object(portraits=_list(character=TEXT, text=TEXT))


class ClaudeError(Exception):
    """Claude gave no usable answer. The message is safe to log: it holds no story."""


def find_claude():
    found = shutil.which("claude")
    if found and not found.lower().endswith((".cmd", ".bat", ".ps1")):
        return found
    name = "claude.exe" if os.name == "nt" else "claude"
    native = Path.home() / ".local" / "bin" / name
    return str(native) if native.exists() else None


def plan_environment():
    return {k: v for k, v in os.environ.items() if k not in PAID_ACCOUNT_SETTINGS}


def run_claude(arguments, **options):
    program = find_claude()
    if not program:
        raise ClaudeError("Claude Code was not found. Run Setup.bat again.")
    # Stops a black window flashing up on Windows each time.
    options.setdefault("creationflags", getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return subprocess.run([program, *arguments], env=plan_environment(), **options)


def sign_in_status():
    """What Claude Code says about its sign-in, as a dictionary."""
    done = run_claude(["auth", "status"], capture_output=True, encoding="utf-8", errors="replace")
    try:
        return json.loads(done.stdout)
    except ValueError:
        return {}


def ask(prompt, schema, folder, model=""):
    """Send one request and return the answer as a dictionary matching the schema."""
    arguments = [
        "-p",
        "--safe-mode",
        "--strict-mcp-config",
        "--tools", "",
        "--no-session-persistence",
        "--output-format", "json",
        "--system-prompt-file", str(HERE / "dungeon_master.md"),
        "--json-schema", json.dumps(schema),
    ]
    if model:
        arguments += ["--model", model]
    try:
        done = run_claude(
            arguments,
            input=prompt,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            cwd=folder,
            timeout=TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired:
        raise ClaudeError("Claude took too long to answer") from None
    except OSError as error:
        raise ClaudeError(f"Claude Code did not start ({type(error).__name__})") from None
    try:
        reply = json.loads(done.stdout)
    except ValueError:
        reply = None
    if not isinstance(reply, dict):
        raise ClaudeError(f"Claude Code stopped early: {done.stderr.strip()[:300]}")
    if reply.get("is_error"):
        raise ClaudeError(f"Claude Code reported: {str(reply.get('result'))[:300]}")
    answer = reply.get("structured_output")
    if answer is None:
        try:
            answer = json.loads(reply.get("result") or "")
        except ValueError:
            pass
    if not isinstance(answer, dict) or any(key not in answer for key in schema["required"]):
        raise ClaudeError("Claude's answer was not in the expected form")
    return answer
