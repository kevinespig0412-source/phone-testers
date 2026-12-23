"""Offline tests for the pre-run positioning stage (scripts/setup_ctl.py and scripts/setup_stage.sh)."""
import contextlib
import io
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import setup_ctl  # noqa: E402


ANDROID_XML = """<?xml version='1.0' encoding='UTF-8' standalone='yes' ?>
<hierarchy rotation="0">
  <node index="0" text="Welcome" class="android.widget.TextView" clickable="false" checkable="false" bounds="[40,120][500,200]" />
  <node index="1" text="" content-desc="Username" class="android.widget.EditText" clickable="true" checkable="false" bounds="[40,300][1040,420]" />
  <node index="2" text="Use staging" class="android.widget.Switch" clickable="true" checkable="true" checked="false" bounds="[40,460][1040,560]" />
  <node index="3" text="Sign in" class="android.widget.Button" clickable="true" checkable="false" bounds="[40,620][1040,740]" />
</hierarchy>"""

IOS_TREE = json.dumps([{
    "type": "Application",
    "frame": {"x": 0, "y": 0, "width": 390, "height": 844},
    "children": [
        {"type": "StaticText", "AXLabel": "Welcome", "frame": {"x": 20, "y": 80, "width": 200, "height": 30}},
        {"type": "TextField", "AXLabel": "Email", "AXValue": "", "frame": {"x": 20, "y": 160, "width": 350, "height": 48}},
        {"type": "Switch", "AXLabel": "Staging mock", "AXValue": "0", "frame": {"x": 20, "y": 240, "width": 350, "height": 90}},
        {"type": "Button", "AXLabel": "Continue", "frame": {"x": 20, "y": 380, "width": 350, "height": 50}},
    ],
}])


class SetupController(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.state_file = self.dir / "state.json"

    def run_ctl(self, *argv, runner, env=None):
        full_env = dict(os.environ, RUNNER_TEMP=str(self.dir), SETUP_STATE_FILE=str(self.state_file), UDID="SIM-1")
        if env:
            full_env.update(env)
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.dict(os.environ, full_env, clear=False), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = setup_ctl.main(list(argv), runner=runner, sleeper=lambda _: None)
        return code, out.getvalue(), err.getvalue()

    def test_android_inspect_tap_type_scroll_and_done(self):
        calls = []

        def fake_run(cmd, **_kwargs):
            calls.append(cmd)
            res = mock.Mock(returncode=0, stdout="", stderr="")
            if cmd[1:3] == ["shell", "wm"]:
                res.stdout = "Physical size: 1080x2400\n"
            elif cmd[1:3] == ["exec-out", "cat"]:
                res.stdout = ANDROID_XML
            return res

        code, out, _ = self.run_ctl("--platform", "android", "inspect", runner=fake_run, env={"ECR_REAL_ADB": "/custom/adb"})
        self.assertEqual(code, 0)
        self.assertEqual(calls[0][0], "/custom/adb")
        self.assertIn('UI (1080x2400 px, 4 elements):', out)
        self.assertIn('- field "Username" centre=(540,360) bounds=(40,300,1000,120)', out)
        self.assertIn('- switch "Use staging" value "0" centre=(540,510) bounds=(40,460,1000,100)', out)
        self.assertIn('- button "Sign in" centre=(540,680)', out)

        code, out, _ = self.run_ctl("--platform", "android", "tap-type", "540", "360", "tester@example.com", runner=fake_run)
        self.assertEqual(code, 0)
        self.assertNotIn("screenshot", out.lower())
        self.assertTrue(any(c[1:5] == ["shell", "input", "tap", "540"] for c in calls))

        code, _, _ = self.run_ctl("--platform", "android", "scroll", "down", runner=fake_run)
        self.assertEqual(code, 0)
        self.assertTrue(any(c[1:4] == ["shell", "input", "swipe"] for c in calls))

        code, out, _ = self.run_ctl("--platform", "android", "done", "Home", runner=fake_run)
        self.assertEqual(code, 0)
        self.assertIn("SETUP_DONE", out)
        state = json.loads(self.state_file.read_text(encoding="utf-8"))
        self.assertEqual(state, {"steps": 4, "ready": True, "screen": "Home"})

    def test_android_refuses_xxe_screen_tree(self):
        xxe = "<?xml version='1.0'?><!DOCTYPE foo [<!ENTITY xxe SYSTEM 'file:///etc/passwd'>]><hierarchy><node text='&xxe;' bounds='[0,0][100,100]'/></hierarchy>"

        def fake_run(cmd, **_kwargs):
            res = mock.Mock(returncode=0, stdout="", stderr="")
            if cmd[1:3] == ["shell", "wm"]:
                res.stdout = "Physical size: 1080x2400\n"
            elif cmd[1:3] == ["exec-out", "cat"]:
                res.stdout = xxe
            return res

        code, out, _ = self.run_ctl("--platform", "android", "inspect", runner=fake_run)
        self.assertEqual(code, 0)
        self.assertIn("0 elements", out)

    def test_ios_inspect_tap_type_and_blocked(self):
        calls = []

        def fake_run(cmd, **_kwargs):
            calls.append(cmd)
            res = mock.Mock(returncode=0, stdout="", stderr="")
            if cmd[:2] == ["axe", "describe-ui"]:
                res.stdout = IOS_TREE
            return res

        code, out, _ = self.run_ctl("--platform", "ios", "tap-type", "195", "184", "123456", runner=fake_run)
        self.assertEqual(code, 0)
        self.assertIn('UI (390x844 pt, 4 elements):', out)
        self.assertIn('- field "Email" centre=(195,184) bounds=(20,160,350,48)', out)
        self.assertIn('- switch "Staging mock" value "0" centre=(195,285) bounds=(20,240,350,90)', out)
        self.assertTrue(any(c[:5] == ["axe", "tap", "-x", "195", "-y"] for c in calls))

        code, out, _ = self.run_ctl("--platform", "ios", "blocked", "OTP dialog froze", runner=fake_run)
        self.assertEqual(code, 0)
        self.assertIn("SETUP_BLOCKED", out)
        state = json.loads(self.state_file.read_text(encoding="utf-8"))
        self.assertEqual(state, {"steps": 2, "ready": False, "reason": "OTP dialog froze"})

    def test_invalid_coordinates_and_missing_udid_fail_cleanly(self):
        noop = lambda *_a, **_k: mock.Mock(returncode=0, stdout="[]", stderr="")  # noqa: E731
        code, _, err = self.run_ctl("--platform", "ios", "tap", "nan", "10", runner=noop)
        self.assertEqual(code, 2)
        self.assertIn("finite numbers", err)
        code, _, err = self.run_ctl("--platform", "ios", "inspect", runner=noop, env={"UDID": ""})
        self.assertEqual(code, 2)
        self.assertIn("UDID", err)
        self.assertFalse(self.state_file.exists())

    def test_invalid_wait_and_args_reject_without_updating_state(self):
        slept = []
        noop = lambda *_a, **_k: mock.Mock(returncode=0, stdout="[]", stderr="")  # noqa: E731
        full_env = dict(os.environ, RUNNER_TEMP=str(self.dir), SETUP_STATE_FILE=str(self.state_file), UDID="SIM-1")
        for argv, expected_err in (
            (["--platform", "android", "wait", "nan"], "finite number"),
            (["--platform", "android", "wait", "inf"], "finite number"),
            (["--platform", "ios", "wait", "--", "-inf"], "finite number"),
            (["--platform", "android", "wait", "soon"], "finite number"),
            (["--platform", "android", "tap", "100"], ""),
            (["--platform", "android", "scroll", "sideways"], ""),
        ):
            out, err = io.StringIO(), io.StringIO()
            with mock.patch.dict(os.environ, full_env, clear=False), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = setup_ctl.main(argv, runner=noop, sleeper=slept.append)
            self.assertEqual(code, 2, argv)
            if expected_err:
                self.assertIn(expected_err, err.getvalue(), argv)
        self.assertEqual(slept, [])
        self.assertFalse(self.state_file.exists())

    def test_type_failures_propagate_non_zero_exit_code(self):
        def failing_ios(cmd, **_kwargs):
            if cmd[:2] == ["axe", "describe-ui"]:
                return mock.Mock(returncode=0, stdout=IOS_TREE, stderr="")
            if cmd[:2] == ["axe", "tap"]:
                return mock.Mock(returncode=0, stdout="", stderr="")
            return mock.Mock(returncode=1, stdout="", stderr="simctl/axe failed")

        for argv in (
            ("--platform", "ios", "type", "hello"),
            ("--platform", "ios", "tap-type", "195", "184", "hello"),
        ):
            code, out, err = self.run_ctl(*argv, runner=failing_ios)
            self.assertEqual(code, 1, argv)
            self.assertNotIn("UI (", out)
            self.assertIn("failed to type", err)

        def failing_android(cmd, **_kwargs):
            if cmd[1:4] == ["shell", "input", "text"]:
                return mock.Mock(returncode=1, stdout="", stderr="input failed")
            return mock.Mock(returncode=0, stdout="", stderr="")

        for argv in (
            ("--platform", "android", "type", "hello"),
            ("--platform", "android", "tap-type", "540", "360", "hello"),
        ):
            code, out, err = self.run_ctl(*argv, runner=failing_android)
            self.assertEqual(code, 1, argv)
            self.assertNotIn("UI (", out)
            self.assertIn("failed to type", err)

    def test_done_and_blocked_join_multiword_arguments(self):
        noop = lambda *_a, **_k: mock.Mock(returncode=0, stdout="", stderr="")  # noqa: E731
        code, _, _ = self.run_ctl("--platform", "android", "done", "Home", "screen", runner=noop)
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(self.state_file.read_text(encoding="utf-8"))["screen"], "Home screen")

        code, _, _ = self.run_ctl("--platform", "ios", "blocked", "OTP", "dialog", "froze", runner=noop)
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(self.state_file.read_text(encoding="utf-8"))["reason"], "OTP dialog froze")

        code, _, _ = self.run_ctl("--platform", "android", "done", "   ", runner=noop)
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(self.state_file.read_text(encoding="utf-8"))["screen"], "target")

        code, _, _ = self.run_ctl("--platform", "ios", "blocked", "", runner=noop)
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(self.state_file.read_text(encoding="utf-8"))["reason"], "blocked before target screen")

    def test_large_lists_keep_interactive_controls_first(self):
        many = [{"type": "StaticText", "AXLabel": f"Row {i}", "frame": {"x": 10, "y": 10 + i * 5, "width": 200, "height": 12}} for i in range(90)]
        many.append({"type": "Button", "AXLabel": "Confirm", "frame": {"x": 20, "y": 780, "width": 350, "height": 48}})
        tree = json.dumps([{"type": "Application", "frame": {"x": 0, "y": 0, "width": 390, "height": 844}, "children": many}])
        fake = lambda cmd, **_k: mock.Mock(returncode=0, stdout=tree if cmd[:2] == ["axe", "describe-ui"] else "", stderr="")  # noqa: E731
        code, out, _ = self.run_ctl("--platform", "ios", "inspect", runner=fake)
        self.assertEqual(code, 0)
        self.assertIn('- button "Confirm" centre=(195,804)', out)
        self.assertIn("more elements omitted", out)


class SetupStageScript(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.bin = self.dir / "bin"
        self.bin.mkdir()
        import shutil
        shutil.copytree(ROOT / "scripts", self.dir / "scripts", ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copy(ROOT / "SYSTEM_PROMPT.md", self.dir / "SYSTEM_PROMPT.md")
        (self.dir / "briefs").mkdir()
        (self.dir / "briefs" / "sign_in.md").write_text("# setup\n", encoding="utf-8")
        (self.dir / "fixtures").mkdir()

    def _exe(self, name, body):
        path = self.bin / name
        path.write_text("#!/usr/bin/env bash\n" + body + "\n", encoding="utf-8")
        path.chmod(path.stat().st_mode | stat.S_IXUSR)

    def _run_stage(self, platform="ios", **extra_env):
        env = {k: v for k, v in os.environ.items() if not k.startswith(("ANTHROPIC_", "LLM_", "OPENAI_", "CODEX_", "SETUP_", "START_AT"))}
        env.update(
            PATH=f"{self.bin}:{env.get('PATH', '')}",
            PERSONA="giulia",
            APP_ID="com.example.app",
            UDID="SIM-1",
            FIXTURES_DIR=str(self.dir / "fixtures"),
            RUNNER_TEMP=str(self.dir / "tmp"),
        )
        (self.dir / "tmp").mkdir(exist_ok=True)
        env.update(extra_env)
        return subprocess.run(["bash", "scripts/setup_stage.sh", platform], cwd=self.dir, env=env, capture_output=True, text=True)

    def test_noop_without_setup_brief_or_when_none(self):
        res = self._run_stage()
        self.assertEqual((res.returncode, res.stdout, res.stderr), (0, "", ""))

        (self.dir / "fixtures" / "app.json").write_text(json.dumps({"app_id": "com.example.app", "setup_brief": "briefs/sign_in.md"}), encoding="utf-8")
        res = self._run_stage(SETUP_BRIEF="none")
        self.assertEqual((res.returncode, res.stdout, res.stderr), (0, "", ""))

    def test_ready_leaves_results_clean_and_prints_count_only(self):
        (self.dir / "fixtures" / "app.json").write_text(json.dumps({"app_id": "com.example.app", "setup_brief": "briefs/sign_in.md"}), encoding="utf-8")
        self._exe("axe", 'if [ "$1" = "describe-ui" ]; then printf \'[{"type":"Application","frame":{"x":0,"y":0,"width":390,"height":844},"children":[{"type":"Button","AXLabel":"OK","frame":{"x":10,"y":10,"width":80,"height":44}}]}]\'; fi')
        self._exe("claude", """
            test -f test_account.md || exit 9
            python3 scripts/setup_ctl.py --platform ios inspect >/dev/null
            python3 scripts/setup_ctl.py --platform ios done "Private Account Name" >/dev/null
            printf '{"subtype":"success","is_error":false,"num_turns":2,"result":"Signed in as secret-user"}\\n'
        """)
        res = self._run_stage(TEST_ACCOUNT="user@example.com / super-secret-pw", START_AT="Accounts tab")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertEqual(res.stdout.strip(), "setup: ready (2 steps)")
        for secret in ("super-secret-pw", "Private Account Name", "secret-user"):
            self.assertNotIn(secret, res.stdout + res.stderr)
        self.assertFalse((self.dir / "results" / "_setup").exists())
        self.assertFalse((self.dir / "results" / "giulia").exists())
        self.assertFalse((self.dir / "test_account.md").exists())

    def test_blocked_captures_diagnostic_screenshot_without_leaking_app_text(self):
        (self.dir / "fixtures" / "app.json").write_text(json.dumps({"app_id": "com.example.app", "setup_brief": "briefs/sign_in.md"}), encoding="utf-8")
        # 1x1 valid PNG written by fake xcrun simctl io screenshot
        png_hex = "89504e470d0a1a0a0000000d4948445200000001000000010802000000907753de0000000c4944415408d763f8cfc000000301010018dd8db00000000049454e44ae426082"
        self._exe("xcrun", f"""
            if [ "$1" = "simctl" ] && [ "$2" = "io" ] && [ "$4" = "screenshot" ]; then
              python3 -c 'import sys; open(sys.argv[1],"wb").write(bytes.fromhex("{png_hex}"))' "$6"
            fi
        """)
        self._exe("axe", 'printf \'[{"type":"Application","frame":{"x":0,"y":0,"width":390,"height":844},"children":[]}]\'')
        self._exe("claude", """
            python3 scripts/setup_ctl.py --platform ios inspect >/dev/null
            python3 scripts/setup_ctl.py --platform ios blocked "Sensitive OTP text on screen" >/dev/null
            printf '{"subtype":"success","is_error":false,"num_turns":2,"result":"Sensitive OTP text on screen"}\\n'
        """)
        res = self._run_stage()
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("::error title=setup (giulia)::stopped before the target screen (2 steps)", res.stderr)
        self.assertNotIn("Sensitive OTP text", res.stdout + res.stderr)
        self.assertTrue((self.dir / "results" / "giulia" / "setup-blocked.png").is_file())
        saved = json.loads((self.dir / "results" / "giulia" / "setup-status.json").read_text(encoding="utf-8"))
        self.assertEqual((saved["ready"], saved["steps"], saved["reason"]), (False, 2, "Sensitive OTP text on screen"))

    def test_prompt_command_matches_claude_literal_rule_and_other_clis_full_path(self):
        import re
        from codex_agent import grants

        (self.dir / "fixtures" / "app.json").write_text(json.dumps({"app_id": "com.example.app", "setup_brief": "briefs/sign_in.md"}), encoding="utf-8")
        captured = self.dir / "captured.json"
        self._exe("axe", 'printf \'[{"type":"Application","frame":{"x":0,"y":0,"width":390,"height":844},"children":[]}]\'')
        self._exe("claude", f"""
            python3 - "$@" <<'PY'
import json, sys
args = sys.argv[1:]
prompt = args[args.index("-p") + 1]
allowed = args[args.index("--allowedTools") + 1]
open({json.dumps(str(captured))}, "w", encoding="utf-8").write(json.dumps({{"prompt": prompt, "allowed": allowed}}))
PY
            python3 scripts/setup_ctl.py --platform ios done "Home" >/dev/null
            printf '{{"subtype":"success","is_error":false,"num_turns":1,"result":"Ready"}}\\n'
        """)
        res = self._run_stage()
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        seen = json.loads(captured.read_text(encoding="utf-8"))
        bash_rules = re.findall(r"Bash\(([^)]*?):\*\)", seen["allowed"])
        self.assertEqual(bash_rules, ["python3 scripts/setup_ctl.py"])
        prompt_cmd = re.search(r"Use (python3 [^\n]+?) <command>", seen["prompt"]).group(1)
        # Claude Code matches Bash(prefix:*) literally: the prompt command must start with that exact prefix
        self.assertTrue(prompt_cmd.startswith(bash_rules[0] + " "), (prompt_cmd, bash_rules[0]))

        # Non-Claude CLIs rewrite the rule through grants() to the resolved full path
        codex_captured = self.dir / "codex_captured.json"
        self._exe("codex", f"""
            python3 - "$@" <<'PY'
import json, sys
open({json.dumps(str(codex_captured))}, "w", encoding="utf-8").write(json.dumps(sys.argv[1:]))
PY
            python3 {json.dumps(str((self.dir / "scripts" / "setup_ctl.py").resolve()))} --platform ios done "Home" >/dev/null
            printf '{{"type":"turn.completed","usage":{{"input_tokens":10,"output_tokens":2}}}}\\n'
        """)
        res = self._run_stage(MODEL="codex:gpt-5", OPENAI_API_KEY="sk-test")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        codex_args = json.loads(codex_captured.read_text(encoding="utf-8"))
        codex_prompt_cmd = re.search(r"Use (python3 [^\n]+?) <command>", codex_args[-1]).group(1)
        full_cmds, _, _ = grants(seen["allowed"], self.dir)
        expected_prefix = " ".join(full_cmds[0])
        self.assertTrue(codex_prompt_cmd.startswith(expected_prefix + " "), (codex_prompt_cmd, expected_prefix))


if __name__ == "__main__":
    unittest.main()
