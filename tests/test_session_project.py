"""Checks of session_project.py: which brain project a Claude Code session is about (WORK_PROJECT or sidebar section)."""

import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

MODULE = Path(__file__).resolve().parents[1] / "tools/machine/hooks/session_project.py"
spec = importlib.util.spec_from_file_location("session_project", MODULE)
sp = importlib.util.module_from_spec(spec)
sys.modules["session_project"] = sp
spec.loader.exec_module(sp)

SESSION = "local_0000-aaaa"

MAP = {
    "brains": [
        {
            "name": "brain-acme",
            "clients": [
                {"name": "acme", "archived": False, "projects": [{"name": "ops", "client": "acme", "archived": False}]},
                {"name": "globex", "archived": False, "projects": [
                    {"name": "web", "client": "globex", "archived": False},
                    {"name": "data", "client": "globex", "archived": False},
                ]},
                {"name": "umbrella", "archived": False, "projects": []},
            ],
            "internal": [{"name": "setup", "kind": "internal"}],
        },
        {
            "name": "brain-initech",
            "clients": [],
            "internal": [{"name": "setup", "kind": "internal"}, {"name": "hiring", "kind": "internal"}],
        },
    ]
}


def prefs(session: str = SESSION, group: str = "cg-2", name: str = "Acme Corp") -> dict:
    return {"preferences": {"epitaxyPrefs": {"dframe-group-scopes": {
        "scope-a": {"groups": [{"id": "cg-1", "name": "Other"}], "assignments": {"code:local_other": "cg-1"}},
        "scope-b": {"groups": [{"id": "cg-2", "name": name, "mode": 1}], "assignments": {f"code:{session}": group}},
    }}}}


class SlugTest(unittest.TestCase):
    def test_cases(self) -> None:
        self.assertEqual(sp.slug("Globex Media"), "globex-media")
        self.assertEqual(sp.slug("Équipe Données"), "equipe-donnees")
        self.assertEqual(sp.slug("  --Acme_Corp!! "), "acme-corp")
        self.assertEqual(sp.slug(""), "")


class PrefsTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.path = Path(self._tmp.name) / "prefs.json"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def write(self, data) -> None:
        self.path.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")

    def test_prefs_path_override_and_default(self) -> None:
        self.assertEqual(sp.prefs_path({"WORK_CLAUDE_DESKTOP_PREFS": "/x/p.json"}), Path("/x/p.json"))
        self.assertEqual(sp.prefs_path({}).name, "claude_desktop_config.json")

    def test_section_in_second_scope(self) -> None:
        self.write(prefs())
        self.assertEqual(sp.section_of(SESSION, self.path), "Acme Corp")

    def test_unknown_session(self) -> None:
        self.write(prefs())
        self.assertIsNone(sp.section_of("local_unknown", self.path))

    def test_group_id_absent(self) -> None:
        self.write(prefs(group="cg-missing"))
        self.assertIsNone(sp.section_of(SESSION, self.path))

    def test_problems_give_none(self) -> None:
        self.assertIsNone(sp.section_of(SESSION, self.path))  # missing file
        for content in ("{not json", "[]", {}, {"preferences": {"epitaxyPrefs": {}}},
                        {"preferences": {"epitaxyPrefs": {"dframe-group-scopes": {"s": {"groups": 3, "assignments": []}}}}},
                        {"preferences": {"epitaxyPrefs": {"dframe-group-scopes": "x"}}}):
            self.write(content)
            self.assertIsNone(sp.section_of(SESSION, self.path), content)

    def test_hint_precedence(self) -> None:
        self.write(prefs())
        env = {"WORK_CLAUDE_DESKTOP_PREFS": str(self.path), "CLAUDE_CODE_HOST_SESSION_ID": SESSION}
        self.assertEqual(sp.hint(env), ("sidebar section", "Acme Corp"))
        self.assertEqual(sp.hint({**env, "WORK_PROJECT": " ops "}), ("variable WORK_PROJECT", "ops"))
        self.assertEqual(sp.hint({**env, "WORK_PROJECT": "   "}), ("sidebar section", "Acme Corp"))

    def test_hint_none(self) -> None:
        self.write(prefs())
        self.assertIsNone(sp.hint({"WORK_CLAUDE_DESKTOP_PREFS": str(self.path)}))
        self.assertIsNone(sp.hint({"WORK_CLAUDE_DESKTOP_PREFS": str(self.path), "CLAUDE_CODE_HOST_SESSION_ID": "local_unknown"}))


class ResolveTest(unittest.TestCase):
    def test_client_with_one_project(self) -> None:
        match = sp.resolve("Acme", MAP)
        self.assertEqual((match["kind"], match["brain"], match["client"], match["project"]), ("project", "brain-acme", "acme", "ops"))

    def test_client_with_several_projects(self) -> None:
        match = sp.resolve("Globex", MAP)
        self.assertEqual(match["kind"], "choices")
        self.assertEqual(match["choices"], [("brain-acme", "web"), ("brain-acme", "data")])

    def test_client_without_live_project(self) -> None:
        self.assertEqual(sp.resolve("Umbrella", MAP)["kind"], "noproject")

    def test_ambiguous_project(self) -> None:
        match = sp.resolve("setup", MAP)
        self.assertEqual(match["kind"], "choices")
        self.assertEqual(match["choices"], [("brain-acme", "setup"), ("brain-initech", "setup")])

    def test_left_right_forms(self) -> None:
        for name in ("brain-initech/setup", "initech/setup", "Initech/Setup"):
            match = sp.resolve(name, MAP)
            self.assertEqual((match["kind"], match["brain"], match["project"], match["client"]), ("project", "brain-initech", "setup", None))
        match = sp.resolve("globex/data", MAP)
        self.assertEqual((match["brain"], match["client"], match["project"]), ("brain-acme", "globex", "data"))

    def test_brain_gives_its_internal_projects(self) -> None:
        for name in ("Initech", "brain-initech"):
            match = sp.resolve(name, MAP)
            self.assertEqual(match["kind"], "brain-choices")
            self.assertEqual(match["choices"], [("brain-initech", "setup"), ("brain-initech", "hiring")])

    def test_no_match(self) -> None:
        self.assertEqual(sp.resolve("nothing", MAP)["kind"], "none")
        self.assertEqual(sp.resolve("initech/nothing", MAP)["kind"], "none")


class BlockTest(unittest.TestCase):
    ENV = {"WORK_PROJECT": "Acme"}

    @staticmethod
    def fake(brief="Brief of ops: 3 open actions.", map_out=None):
        calls = []

        def run(args):
            calls.append(args)
            if args[0] == "map":
                return json.dumps(MAP) if map_out is None else map_out
            return brief

        run.calls = calls
        return run

    def test_single_project_with_brief(self) -> None:
        run = self.fake()
        text = sp.block(self.ENV, Path("."), run)
        first, _, rest = text.partition("\n")
        self.assertTrue(first.startswith("Session context: variable WORK_PROJECT « Acme » → project ops (client acme, brain brain-acme)."))
        self.assertTrue(first.endswith("Its brief:"))
        self.assertEqual(rest, "Brief of ops: 3 open actions.")
        self.assertEqual(run.calls[1][:4], ["brief", "ops", "--brain", "brain-acme"])

    def test_internal_project_has_no_client(self) -> None:
        text = sp.block({"WORK_PROJECT": "initech/hiring"}, Path("."), self.fake())
        self.assertIn("project hiring (brain brain-initech).", text)
        self.assertNotIn("client", text.split("\n")[0].split("→")[1].split("Questions")[0])

    def test_brief_failure_keeps_the_header(self) -> None:
        text = sp.block(self.ENV, Path("."), self.fake(brief=None))
        self.assertTrue(text.startswith("Session context:"))
        self.assertTrue(text.endswith("Its brief:"))
        self.assertNotIn("\n", text)

    def test_choices(self) -> None:
        text = sp.block({"WORK_PROJECT": "Globex"}, Path("."), self.fake())
        self.assertIn("→ client globex in brain brain-acme, projects: web, data. Questions in this session are about one of them", text)
        self.assertIn("brief <project> --brain <brain>", text)
        across = sp.block({"WORK_PROJECT": "setup"}, Path("."), self.fake())
        self.assertIn("projects: brain-acme/setup, brain-initech/setup.", across)
        brain = sp.block({"WORK_PROJECT": "Initech"}, Path("."), self.fake())
        self.assertIn("→ brain brain-initech, projects: setup, hiring.", brain)

    def test_no_match_and_no_live_project(self) -> None:
        text = sp.block({"WORK_PROJECT": "nothing"}, Path("."), self.fake())
        self.assertIn("matches no live project, client or brain", text)
        self.assertIn("has no live project", sp.block({"WORK_PROJECT": "umbrella"}, Path("."), self.fake()))

    def test_failures_give_nothing(self) -> None:
        self.assertEqual(sp.block(self.ENV, Path("."), self.fake(map_out="")), "")
        self.assertEqual(sp.block(self.ENV, Path("."), lambda args: None), "")
        self.assertEqual(sp.block(self.ENV, Path("."), self.fake(map_out="{bad")), "")

        def boom(args):
            raise RuntimeError("boom")

        self.assertEqual(sp.block(self.ENV, Path("."), boom), "")
        self.assertEqual(sp.block({}, Path("."), self.fake()), "")

    def test_cap(self) -> None:
        text = sp.block(self.ENV, Path("."), self.fake(brief="\n".join("word " * 20 for _ in range(60))))
        self.assertLessEqual(len(text.split()), 500)


if __name__ == "__main__":
    unittest.main()
