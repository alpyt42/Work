"""Which brain project a Claude Code session is about, for the SessionStart hook (stdlib only).

The hint is the env var `WORK_PROJECT` (set by a saved local environment of the Claude desktop app), else the
name of the sidebar section the session is filed in. The section comes from the desktop app's prefs file, an
undocumented internal format: it is read only, only the session's own section name is taken from it, and any
surprise (missing file, other layout) just means "no hint". The hint is matched, on slugs, against the projects,
clients and brains of `brain-state.py map --json`, and `block()` builds the short "Session context" text (with the
project brief when the match is a single project). `block()` never raises: any failure gives an empty string.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import unicodedata
from pathlib import Path

RUN_TIMEOUT = 2.5
MAX_WORDS = 500
HOST_ID_VAR = "CLAUDE_CODE_HOST_SESSION_ID"
PREFS_VAR = "WORK_CLAUDE_DESKTOP_PREFS"


def slug(text: str) -> str:
    """Accent-folded, lowercase, non-alphanumeric runs turned into `-`: `Équipe Données` -> `equipe-donnees`."""
    folded = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", "-", folded.lower()).strip("-")


def prefs_path(environ) -> Path:
    """The desktop app's prefs file: `WORK_CLAUDE_DESKTOP_PREFS`, else the usual place of the platform."""
    override = environ.get(PREFS_VAR)
    if override:
        return Path(override)
    if sys.platform == "darwin":
        return Path.home() / "Library/Application Support/Claude/claude_desktop_config.json"
    if sys.platform.startswith("win"):
        appdata = environ.get("APPDATA")
        return (Path(appdata) if appdata else Path.home() / "AppData/Roaming") / "Claude/claude_desktop_config.json"
    config = environ.get("XDG_CONFIG_HOME")
    return (Path(config) if config else Path.home() / ".config") / "Claude/claude_desktop_config.json"


def section_of(session_id: str, path: Path) -> str | None:
    """Name of the sidebar section holding the session, or None on any problem. Nothing else is read out of the file."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        scopes = data["preferences"]["epitaxyPrefs"]["dframe-group-scopes"]
        key = f"code:{session_id}"
        for scope in scopes.values():
            group_id = scope["assignments"].get(key)
            if not isinstance(group_id, str):
                continue
            for group in scope["groups"]:
                if group.get("id") == group_id and isinstance(group.get("name"), str) and group["name"].strip():
                    return group["name"].strip()
    except Exception:
        return None
    return None


def hint(environ) -> tuple[str, str] | None:
    """`(label, value)`: `WORK_PROJECT` first, else the session's sidebar section; None without either."""
    value = (environ.get("WORK_PROJECT") or "").strip()
    if value:
        return "variable WORK_PROJECT", value
    session_id = (environ.get(HOST_ID_VAR) or "").strip()
    if session_id:
        name = section_of(session_id, prefs_path(environ))
        if name:
            return "sidebar section", name
    return None


def _brain_keys(brain: dict) -> set[str]:
    name = str(brain.get("name", ""))
    return {slug(name), slug(name.removeprefix("brain-"))}


def _entries(data: dict) -> list[tuple[str, str | None, str]]:
    """Every live project as (brain, client or None, project)."""
    found: list[tuple[str, str | None, str]] = []
    for brain in data.get("brains", []):
        for client in brain.get("clients", []):
            for project in client.get("projects", []):
                found.append((brain["name"], client["name"], project["name"]))
        for project in brain.get("internal", []):
            found.append((brain["name"], None, project["name"]))
    return found


def _result(kind: str, entries: list[tuple[str, str | None, str]] | None = None, scope: str = "") -> dict:
    entries = entries or []
    result = {"kind": kind, "brain": None, "client": None, "project": None, "scope": scope,
              "choices": [(brain, project) for brain, _client, project in entries]}
    if kind == "project":
        result["brain"], result["client"], result["project"] = entries[0]
    return result


def _pick(entries: list[tuple[str, str | None, str]], scope: str = "") -> dict:
    return _result("project", entries) if len(entries) == 1 else _result("choices", entries, scope)


def resolve(name: str, data: dict) -> dict:
    """Match `name` against `data` (parsed `map --json`).

    Returns {"kind": project | choices | noproject | brain-choices | none, "brain", "client", "project", "scope", "choices"}
    with the choices as (brain, project) pairs. A `left/right` name selects the project `right` of the brain or client `left`.
    """
    entries = _entries(data)
    brains = data.get("brains", [])
    if "/" in name:
        left, right = (slug(part) for part in name.split("/", 1))
        brain_names = {b["name"] for b in brains if left in _brain_keys(b)}
        hits = [e for e in entries if slug(e[2]) == right and ((e[0] in brain_names) or (e[1] is not None and slug(e[1]) == left))]
        if hits:
            return _pick(hits)
    key = slug(name)
    hits = [e for e in entries if slug(e[2]) == key]
    if hits:
        return _pick(hits)
    clients = sorted({(b["name"], c["name"]) for b in brains for c in b.get("clients", []) if slug(c["name"]) == key})
    if clients:
        live = [e for e in entries if e[1] is not None and (e[0], e[1]) in clients]
        scope = f"client {clients[0][1]} in brain {clients[0][0]}" if len(clients) == 1 else f"client {clients[0][1]}"
        return _pick(live, scope) if live else {**_result("noproject"), "scope": scope, "client": clients[0][1]}
    matching = [b for b in brains if key in _brain_keys(b)]
    if matching:
        internal = [e for e in entries if e[1] is None and e[0] in {b["name"] for b in matching}]
        if internal:
            return _result("brain-choices", internal, f"brain {matching[0]['name']}")
    return _result("none")


def _cap(text: str, limit: int = MAX_WORDS) -> str:
    """At most `limit` words, keeping the line breaks of what is kept."""
    kept: list[str] = []
    count = 0
    for line in text.splitlines():
        words = line.split()
        if count + len(words) > limit:
            kept.append(" ".join(words[: limit - count]))
            break
        kept.append(line)
        count += len(words)
    return "\n".join(kept)


def default_run(root: Path):
    def run(args: list[str]) -> str | None:
        try:
            result = subprocess.run(
                ["uv", "run", "--quiet", "--no-project", str(root / "tools/brain/brain-state.py"), *args],
                cwd=str(root), capture_output=True, text=True, encoding="utf-8", timeout=RUN_TIMEOUT, stdin=subprocess.DEVNULL,
            )
        except (OSError, subprocess.SubprocessError):
            return None
        return result.stdout if result.returncode == 0 else None

    return run


def _choices_text(match: dict) -> str:
    pairs = match["choices"]
    if len({brain for brain, _p in pairs}) == 1:
        names = ", ".join(project for _b, project in pairs)
    else:
        names = ", ".join(f"{brain}/{project}" for brain, project in pairs)
    return f"{match['scope']}, projects: {names}" if match["scope"] else f"projects: {names}"


def block(environ, root: Path, run=None) -> str:
    """The "Session context" text for this session, or "" without a hint or on any failure."""
    try:
        found = hint(environ)
        if found is None:
            return ""
        label, name = found
        run = run or default_run(Path(root))
        raw = run(["map", "--json"])
        if not raw:
            return ""
        match = resolve(name, json.loads(raw))
        head = f"Session context: {label} « {name} » → "
        if match["kind"] == "project":
            where = f"client {match['client']}, " if match["client"] else ""
            text = (f"{head}project {match['project']} ({where}brain {match['brain']}). Questions in this session are about this "
                    "project unless the user names another one. Its brief:")
            brief = run(["brief", match["project"], "--brain", match["brain"], "--words", "60", "--limit", "5", "--decisions", "3"])
            if brief and brief.strip():
                text += "\n" + brief.strip()
        elif match["kind"] in ("choices", "brain-choices"):
            text = (f"{head}{_choices_text(match)}. Questions in this session are about one of them: load "
                    f"uv run tools/brain/brain-state.py brief <project> --brain <brain> once the question tells which.")
        elif match["kind"] == "noproject":
            text = (f"{head}{match['scope']} has no live project (uv run tools/brain/brain-state.py map); "
                    "treat it as a hint about the topic.")
        else:
            text = (f"Session context: {label} « {name} » matches no live project, client or brain "
                    "(uv run tools/brain/brain-state.py map); treat it as a hint about the topic.")
        return _cap(text)
    except Exception:  # never disturb the session
        return ""
