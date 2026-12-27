"""Shows the game on the website's private play page, for anyone who isn't on Discord.

This goes straight to the website, behind the family password, and never to GitHub.
It holds only what the players in the story channel can already see.
"""

import http.client
import json
import urllib.error
import urllib.request

from sheets import SheetsError
from website import character_id

ROUNDS_SHOWN = 12


def view(state, turns, waiting, writing=False):
    """What the play page shows. Turns are the open round's, read from Discord just now."""
    def by_id(values):
        return {character_id(name): value for name, value in values.items()}

    rounds = [dict(r, turns=_turns(r["turns"]), rolls=by_id(r["rolls"]), answers=[
        dict(a, asked=_turns(a["asked"])) for a in r["answers"]]) for r in state["rounds"]]
    if rounds:
        rounds[-1].update(turns=_turns(turns), rolls=by_id(state["rolls"]))
        if state["questions"]:
            asked = [[q["character"], q["text"], *([q["id"]] if "id" in q else [])] for q in state["questions"]]
            rounds[-1]["answers"].append({"asked": _turns(asked), "answer": ""})
    return {
        "started": state["started"],
        "writing": writing,
        "resting": state["told_about_failure"],
        "round": state["round"],
        "closes": int(state["deadline"]),
        "recap": state["recap"],
        "rounds": rounds,
        "waiting": [character_id(name) for name in waiting],
        "to_roll": by_id({n: why for n, why in state["rolls_wanted"].items() if n not in state["rolls"]}),
        "players": by_id({
            p["character"]: {"mode": p["mode"], "away": p["away"], "skipping": p["character"] in state["skips"]}
            for p in state["players"].values()}),
        "background": by_id(state["background"]),
    }


def _turns(pairs):
    """Each is a name, the text, the Discord message id and whether it came from the website.

    Older saves lack the last two, and questions lack the last. The website can only edit its own."""
    return [{"who": character_id(name), "text": text, **dict(zip(("id", "web"), rest))} for name, text, *rest in pairs]


def send(address, key, contents):
    request = urllib.request.Request(
        address.rstrip("/") + "/api/table", method="PUT", data=json.dumps(contents).encode("utf-8"))
    request.add_header("User-Agent", "private-family-game")
    request.add_header("Content-Type", "application/json")
    # Unredirected, so the key can't follow a redirect to another site.
    request.add_unredirected_header("Authorization", "Bearer " + key)
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            response.read()
    except urllib.error.HTTPError as error:
        raise SheetsError(f"The website answered {error.code}", error.code) from None
    except (OSError, ValueError, http.client.HTTPException) as error:
        raise SheetsError(f"Could not reach the website ({type(error).__name__})") from None
