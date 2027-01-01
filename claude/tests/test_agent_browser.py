"""claude/bin/agent-browser（ラッパー）と guard-agent-browser.py のテスト。

実行: python3 -m unittest discover -s claude/tests -v （dotfiles 直下で）
"""
import importlib.util
import json
import os
import subprocess
import sys
import unittest
from importlib.machinery import SourceFileLoader

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
WRAPPER = os.path.join(BIN, "agent-browser")
loader = SourceFileLoader("agent_browser_wrapper", WRAPPER)
spec = importlib.util.spec_from_loader(loader.name, loader)
sys.dont_write_bytecode = True
ab = importlib.util.module_from_spec(spec)
loader.exec_module(ab)


class WrapperTest(unittest.TestCase):
    def test_refused(self):
        for argv in (["connect", "9341"], ["--cdp", "9341", "snapshot"], ["--cdp=9341", "snapshot"],
                     ["snapshot", "--cdp", "9341"], ["--observe", "connect", "9341"], ["--session", "x", "connect", "9341"],
                     ["--auto-connect", "open", "x"], ["--profile", "Default", "open", "x"], ["-p", "browserbase", "open", "x"],
                     ["--config", "x.json", "open", "x"], ["--args", "--user-data-dir=/x", "open", "x"],
                     ["auth", "login", "github"], ["state", "load", "a.json"], ["cookies", "set", "--curl", "f"], ["mcp"]):
            with self.subTest(argv=argv):
                self.assertIsNotNone(ab.violation(argv))

    def test_allowed(self):
        for argv in (["open", "http://localhost:3000"], ["snapshot", "-i", "--delta"], ["--observe", "click", "@e2"],
                     ["--session", "x", "fill", "@e1", "connect"], ["fill", "@e1", "--", "--cdp"], ["vitals"],
                     ["find", "text", "state", "click"], ["screenshot", "/tmp/a.png"], ["--version"]):
            with self.subTest(argv=argv):
                self.assertIsNone(ab.violation(argv))

    def test_batch(self):
        self.assertEqual(ab.batch_violation(["open http://localhost", "connect 9341"], None), "connect")
        self.assertEqual(ab.batch_violation([], '[["open","http://localhost"],["connect","9341"]]'), "connect")
        self.assertIsNone(ab.batch_violation(["--bail", "open http://localhost", "click @e1"], None))
        self.assertIsNotNone(ab.batch_violation([], "not json"))

    def test_env_is_cleaned(self):
        env = ab.clean_env({"AGENT_BROWSER_CDP": "9341", "AGENT_BROWSER_PROFILE": "x", "AGENT_BROWSER_CONFIG": "evil",
                            "AGENT_BROWSER_OBSERVE": "1", "PATH": "p"})
        self.assertNotIn("AGENT_BROWSER_CDP", env)
        self.assertNotIn("AGENT_BROWSER_PROFILE", env)
        self.assertNotEqual(env["AGENT_BROWSER_CONFIG"], "evil")
        self.assertEqual(env["AGENT_BROWSER_OBSERVE"], "1")

    def test_exit_code(self):
        r = subprocess.run([WRAPPER, "connect", "9341"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 64)
        self.assertIn("Playwright", r.stderr)


class GuardTest(unittest.TestCase):
    def run_hook(self, cmd, env=None):
        r = subprocess.run(["/usr/bin/python3" if os.path.exists("/usr/bin/python3") else sys.executable,
                            os.path.join(BIN, "guard-agent-browser.py")],
                           input=json.dumps({"tool_name": "Bash", "tool_input": {"command": cmd}}),
                           capture_output=True, text=True, env={**os.environ, **(env or {})})
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)["hookSpecificOutput"]["permissionDecision"] if r.stdout.strip() else None

    def test_cases(self):
        deny = ("npx agent-browser --cdp 9341 snapshot", "npx -y agent-browser@latest open x", "cd x && pnpm dlx agent-browser open x",
                "./node_modules/.bin/agent-browser connect 9341", "A=1 claude/agent-browser/node_modules/.bin/agent-browser open x",
                "npm i -g agent-browser", "npm install agent-browser --global", "brew install agent-browser")
        ok = ("agent-browser open http://localhost:3000", "npm view agent-browser version", "ls claude/agent-browser/node_modules",
              "npm ci --prefix claude/agent-browser", "git commit -m 'npx agent-browser を止める'", "grep -rn 'npx agent-browser' docs")
        for c in deny:
            with self.subTest(cmd=c):
                self.assertEqual(self.run_hook(c), "deny")
        for c in ok:
            with self.subTest(cmd=c):
                self.assertIsNone(self.run_hook(c))

    def test_disabled(self):
        self.assertIsNone(self.run_hook("npx agent-browser", {"CLAUDE_AGENT_BROWSER_GUARD": "0"}))


if __name__ == "__main__":
    unittest.main()
