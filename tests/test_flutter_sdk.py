"""scripts/build/flutter_sdk.sh: offline FVM version validation and matching tests."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "build" / "flutter_sdk.sh"


def _write_lf(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def _find_bash():
    if os.name == "nt":
        for candidate in (
            r"C:\Program Files\Git\usr\bin\bash.exe",
            r"C:\Program Files\Git\bin\bash.exe",
        ):
            if Path(candidate).exists():
                return candidate
    return shutil.which("bash") or "bash"


def _to_posix(path):
    p = Path(path)
    if os.name == "nt" and p.drive:
        return "/" + p.drive[0].lower() + p.as_posix()[2:]
    return p.as_posix()


FAKE_GIT = """#!/usr/bin/env bash
printf '%s\\n' "$*" >> "$GIT_CALLS"
mkdir -p "$RUNNER_TEMP/flutter/bin"
exit 0
"""

FAKE_FLUTTER = """#!/usr/bin/env bash
if [ "${1:-}" = "--version" ]; then
  printf '%s\\n' "$FAKE_FLUTTER_VERSION"
  exit 0
fi
exit 0
"""


class FlutterSdkTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.app = self.base / "app"
        self.app.mkdir()
        self.bin = self.base / "bin"
        self.bin.mkdir()
        self.runner_temp = self.base / "runner"
        self.runner_temp.mkdir()
        self.git_calls_file = self.base / "git_calls.txt"
        self.bash = _find_bash()

        _write_lf(self.bin / "git", FAKE_GIT)
        (self.bin / "git").chmod(0o755)
        if os.name == "nt" or not shutil.which("python3"):
            wrapper = f'#!/usr/bin/env bash\nexec "{_to_posix(sys.executable)}" "$@"\n'
            _write_lf(self.bin / "python3", wrapper)
            (self.bin / "python3").chmod(0o755)

    def tearDown(self):
        self.tmp.cleanup()

    def _run_sdk(self, config_text=None, config_rel=".fvmrc", flutter_version=None):
        fvmrc = self.app / ".fvmrc"
        fvm_json = self.app / ".fvm" / "fvm_config.json"
        for p in (fvmrc, fvm_json):
            if p.exists():
                p.unlink()
        if self.git_calls_file.exists():
            self.git_calls_file.unlink()
        if config_text is not None:
            target = self.app / config_rel
            target.parent.mkdir(parents=True, exist_ok=True)
            _write_lf(target, config_text)
        flutter_bin = self.bin / "flutter"
        if flutter_version is not None:
            _write_lf(flutter_bin, FAKE_FLUTTER)
            flutter_bin.chmod(0o755)
        elif flutter_bin.exists():
            flutter_bin.unlink()

        bin_posix = _to_posix(self.bin)
        if os.name == "nt":
            # Git Bash ignores caller PATH for extensionless shims unless set inside bash.
            env_path = f"{bin_posix}:/usr/bin:/bin"
            runner_temp = _to_posix(self.runner_temp)
            git_calls = _to_posix(self.git_calls_file)
            script_arg = _to_posix(SCRIPT)
            prefix = f'export PATH="{env_path}"; '
        else:
            env_path = f"{self.bin}{os.pathsep}{os.environ.get('PATH', '')}"
            runner_temp = str(self.runner_temp)
            git_calls = str(self.git_calls_file)
            script_arg = str(SCRIPT)
            prefix = ""

        env = dict(
            os.environ,
            PATH=env_path,
            RUNNER_TEMP=runner_temp,
            GIT_CALLS=git_calls,
            FAKE_FLUTTER_VERSION=flutter_version or "",
        )
        proc = subprocess.run(
            [
                self.bash,
                "-c",
                f'{prefix}set -uo pipefail; q() {{ "$@"; }}; source "{script_arg}"; flutter_sdk',
            ],
            cwd=self.app,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        calls = (
            self.git_calls_file.read_text(encoding="utf-8").splitlines()
            if self.git_calls_file.exists()
            else []
        )
        return proc, calls

    def test_rejects_option_injection_and_control_chars(self):
        cases = [
            "--upload-pack=/tmp/evil",
            "-b",
            "3.24.0\n::error::spoof",
            "3.24.0\r::error::spoof",
            "3.24.0 foo",
            "../3.24.0",
            "3.24.0//beta",
            "3.24.0/",
            "3.24.0.",
        ]
        for raw in cases:
            with self.subTest(version=raw):
                proc, calls = self._run_sdk(json.dumps({"flutter": raw}))
                self.assertNotEqual(proc.returncode, 0, f"accepted invalid ref {raw!r}")
                self.assertEqual(calls, [])
                combined = proc.stdout + proc.stderr
                self.assertNotIn(raw, combined)
                self.assertIn("::error::", combined)

    def test_ignores_non_string_fvm_values_and_non_object_json(self):
        for payload in (
            "[]",
            '{"flutter": 123}',
            '{"flutter": ["3.24.0"]}',
            '{"flutter": {"v": "3.24.0"}}',
        ):
            with self.subTest(payload=payload):
                proc, calls = self._run_sdk(payload)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual(
                    calls,
                    [f"clone --depth 1 -b stable -- https://github.com/flutter/flutter.git {_to_posix(self.runner_temp)}/flutter"],
                )

    def test_version_check_uses_literal_match(self):
        proc, calls = self._run_sdk(
            json.dumps({"flutter": "3.24.0"}),
            flutter_version="Flutter 3x24y0 • channel stable",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(
            calls,
            [f"clone --depth 1 -b 3.24.0 -- https://github.com/flutter/flutter.git {_to_posix(self.runner_temp)}/flutter"],
        )

        proc2, calls2 = self._run_sdk(
            json.dumps({"flutter": "3.24.0"}),
            flutter_version="Flutter 3.24.0 • channel stable",
        )
        self.assertEqual(proc2.returncode, 0, proc2.stderr)
        self.assertEqual(calls2, [])

    def test_accepts_valid_refs_and_strips_channel_suffix(self):
        for raw, expected in (
            ("3.24.0@stable", "3.24.0"),
            ("3.24.0-0.1.pre", "3.24.0-0.1.pre"),
            ("custom/3.24", "custom/3.24"),
        ):
            with self.subTest(raw=raw):
                proc, calls = self._run_sdk(
                    json.dumps({"flutterSdkVersion": raw}),
                    config_rel=".fvm/fvm_config.json",
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual(
                    calls,
                    [f"clone --depth 1 -b {expected} -- https://github.com/flutter/flutter.git {_to_posix(self.runner_temp)}/flutter"],
                )


if __name__ == "__main__":
    unittest.main()
