"""claude/bin/agent-browser（ラッパー）のテスト。

実行: python3 -m unittest discover -s claude/tests -v （dotfiles 直下で）
"""
import importlib.util
import os
import re
import sys
import unittest
from importlib.machinery import SourceFileLoader
from unittest import mock

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
loader = SourceFileLoader("agent_browser_wrapper", os.path.join(BIN, "agent-browser"))
sys.dont_write_bytecode = True
ab = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
loader.exec_module(ab)


class WrapperTest(unittest.TestCase):
    def run_main(self, argv, who=("me", "9333"), env=None):
        """本体に渡る (引数, 環境変数) を返す。断られたら終了コード。"""
        with mock.patch.object(ab, "company", return_value=who), mock.patch.object(ab.os, "execve") as ex, \
             mock.patch.object(ab.os.path, "exists", return_value=True), \
             mock.patch.dict(os.environ, env or {}, clear=True), mock.patch.object(sys, "argv", ["agent-browser", *argv]), \
             mock.patch("sys.stderr"):
            rc = ab.main()
            return (ex.call_args[0][1][1:], ex.call_args[0][2]) if ex.called else rc

    def test_ports_match_profiles(self):
        src = open(os.path.join(BIN, "..", "op-agent", "profiles.mjs"), encoding="utf-8").read()
        self.assertEqual(set(re.findall(r"port: (\d+)", src)), ab.COMPANY_PORTS)

    def test_company_alias_and_pin(self):
        pref = ("preferred-inc", "9341")
        for argv, want in ((["connect", "company"], ["connect", "9341"]), (["--cdp", "company", "snapshot"], ["--cdp", "9341", "snapshot"]),
                           (["--cdp=company", "snapshot"], ["--cdp=9341", "snapshot"])):
            with self.subTest(argv=argv):
                args, env = self.run_main(argv, pref)
                self.assertEqual(args, want)
                self.assertEqual(env["AGENT_BROWSER_PIN_TAB"], "1")

    def test_other_company_is_refused_only_from_company_dir(self):
        pref = ("preferred-inc", "9341")
        for argv in (["connect", "9343"], ["--cdp=9343", "snapshot"], ["connect", "ws://127.0.0.1:9343/devtools/browser/x"]):
            self.assertEqual(self.run_main(argv, pref), 64)
        self.assertEqual(self.run_main(["get", "url"], pref, {"AGENT_BROWSER_CDP": "9343"}), 64)
        self.assertEqual(self.run_main(["connect", "9343"])[0], ["connect", "9343"])      # me からは自由
        self.assertEqual(self.run_main(["connect", "9222"], pref)[0], ["connect", "9222"])  # 会社以外のブラウザも自由

    def test_everything_else_passes_through(self):
        for argv in (["open", "http://localhost"], ["--profile", "Default", "open", "x"], ["auth", "login", "x"], ["batch"],
                     ["--auto-connect", "snapshot"], ["fill", "@e1", "company"]):
            with self.subTest(argv=argv):
                self.assertEqual(self.run_main(argv, ("q2a", "9344"))[0], argv)

    def test_explicit_values_win(self):
        _, env = self.run_main(["open", "x"], env={"AGENT_BROWSER_SESSION": "mine", "AGENT_BROWSER_EXECUTABLE_PATH": "/c"})
        self.assertEqual((env["AGENT_BROWSER_SESSION"], env["AGENT_BROWSER_EXECUTABLE_PATH"]), ("mine", "/c"))
        self.assertNotIn("AGENT_BROWSER_PIN_TAB", env)


if __name__ == "__main__":
    unittest.main()
