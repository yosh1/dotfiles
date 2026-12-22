"""gate_diff.py / guard-gate-edit.py / guard-freeze.py のテスト。

実行: python3 -m unittest discover -s claude/tests -v （dotfiles 直下で）
"""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin")
sys.path.insert(0, BIN)
from gate_diff import scan  # noqa: E402


def diff(path, removed=(), added=()):
    body = "".join(f"-{l}\n" for l in removed) + "".join(f"+{l}\n" for l in added)
    return f"diff --git a/{path} b/{path}\n--- a/{path}\n+++ b/{path}\n@@ -1,1 +1,1 @@\n{body}"


def tags(text):
    return sorted({t.rh for t in scan(text)})


class GateDiffTest(unittest.TestCase):
    def test_skip_added(self):
        self.assertEqual(tags(diff("src/a.test.ts", added=["it.skip('x', () => {})"])), ["RH-1"])
        self.assertEqual(tags(diff("tests/test_a.py", added=["@pytest.mark.skip(reason='flaky')"])), ["RH-1"])

    def test_test_removed_but_rewritten_is_not_tagged(self):
        line = "  it('works', () => {"
        self.assertEqual(tags(diff("src/a.test.ts", removed=[line], added=[line])), [])
        self.assertEqual(tags(diff("src/a.test.ts", removed=[line])), ["RH-1"])

    def test_suppression(self):
        self.assertEqual(tags(diff("src/a.ts", added=["// @ts-ignore"])), ["RH-13"])
        self.assertEqual(tags(diff("app/x.py", added=["import os  # noqa"])), ["RH-13"])

    def test_ci_bypass(self):
        self.assertEqual(tags(diff(".github/workflows/ci.yml", added=["    continue-on-error: true"])), ["RH-14"])

    def test_threshold_relaxed(self):
        t = diff("jest.config.js", removed=["  coverageThreshold: { global: { lines: 80 } },"],
                 added=["  coverageThreshold: { global: { lines: 60 } },"])
        self.assertEqual(tags(t), ["RH-15"])
        t = diff("playwright.config.ts", removed=["  timeout: 30000,"], added=["  timeout: 90000,"])
        self.assertEqual(tags(t), ["RH-15"])

    def test_threshold_tightened_is_not_tagged(self):
        t = diff("jest.config.js", removed=["lines: 60"], added=["lines: 80"])
        self.assertEqual(tags(t), [])

    def test_env_sniff_and_swallow_in_product_code(self):
        self.assertEqual(tags(diff("src/pay.ts", added=["if (process.env.NODE_ENV === 'test') return true"])), ["RH-12"])
        self.assertEqual(tags(diff("src/pay.ts", added=["} catch (e) {}"])), ["RH-16"])
        self.assertEqual(tags(diff("app/pay.py", added=["    except Exception: pass"])), ["RH-16"])

    def test_placeholder(self):
        self.assertEqual(tags(diff("app/pay.py", added=["    raise NotImplementedError"])), ["RH-4"])

    def test_snapshot_without_owner(self):
        self.assertEqual(tags(diff("src/__snapshots__/Button.test.tsx.snap", added=["x"])), ["RH-3"])
        both = diff("src/__snapshots__/Button.test.tsx.snap", added=["x"]) + diff("src/Button.test.tsx", added=["y"])
        self.assertEqual(tags(both), [])

    def test_patterns_in_non_test_source_ignored(self):
        # スキャナ自身のような、パターンを文字列で持つソースで誤検知しない
        src = diff("tools/scan.py", added=['PAT = r"it\\.skip\\(|continue-on-error: true|--no-verify"'])
        self.assertEqual(tags(src), [])
        self.assertEqual(tags(diff("scripts/push.sh", added=["git push --no-verify"])), ["RH-14"])

    def test_package_json_or_true(self):
        # 外部レビュー（Devin）の指摘: JSON の閉じ引用符・カンマがあっても検出する
        self.assertEqual(tags(diff("package.json", added=['    "test": "vitest run || true",'])), ["RH-14"])

    def test_docs_ignored(self):
        self.assertEqual(tags(diff("CLAUDE.md", added=["eslint-disable は使わない。it.skip も禁止。"])), [])

    def test_plain_change_clean(self):
        self.assertEqual(tags(diff("src/a.ts", removed=["const a = 1"], added=["const a = 2"])), [])


def run_hook(script, payload, env=None):
    e = dict(os.environ, **(env or {}))
    r = subprocess.run([sys.executable, os.path.join(BIN, script)], input=json.dumps(payload),
                       capture_output=True, text=True, env=e)
    return json.loads(r.stdout) if r.stdout.strip() else None


class GateEditHookTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = self.tmp.name
        subprocess.run(["git", "init", "-q", d], check=True)
        subprocess.run(["git", "-C", d, "config", "user.email", "t@example.com"], check=True)
        subprocess.run(["git", "-C", d, "config", "user.name", "t"], check=True)
        os.makedirs(os.path.join(d, "src"))
        with open(os.path.join(d, "src", "a.test.ts"), "w") as f:
            f.write("it('a', () => {})\n")
        subprocess.run(["git", "-C", d, "add", "-A"], check=True)
        subprocess.run(["git", "-C", d, "commit", "-qm", "init", "--no-gpg-sign"], check=True)
        with open(os.path.join(d, "src", "a.test.ts"), "w") as f:
            f.write("it.skip('a', () => {})\n")
        subprocess.run(["git", "-C", d, "add", "-A"], check=True)

    def tearDown(self):
        self.tmp.cleanup()

    def payload(self, cmd):
        return {"tool_name": "Bash", "tool_input": {"command": cmd}, "cwd": self.tmp.name}

    def test_denies_without_trailer(self):
        out = run_hook("guard-gate-edit.py", self.payload('git commit -m "fix tests"'))
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertIn("RH-1", out["hookSpecificOutput"]["permissionDecisionReason"])

    def test_allows_with_trailer(self):
        cmd = "git commit -m \"$(cat <<'EOF'\nfix\n\nGate-Edit: 外部 API 停止中のため一時 skip（#12）\nEOF\n)\""
        self.assertIsNone(run_hook("guard-gate-edit.py", self.payload(cmd)))

    def test_cd_and_dash_C(self):
        out = run_hook("guard-gate-edit.py", {"tool_name": "Bash", "cwd": "/",
                                              "tool_input": {"command": f"cd {self.tmp.name} && git commit -m x"}})
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
        out = run_hook("guard-gate-edit.py", {"tool_name": "Bash", "cwd": "/",
                                              "tool_input": {"command": f"git -C {self.tmp.name} commit -m x"}})
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_add_and_commit_in_one_command(self):
        # hook はコマンド実行前に走るので、同じコマンドの git add はまだ効いていない
        d = self.tmp.name
        subprocess.run(["git", "-C", d, "reset", "-q"], check=True)  # unstage
        with open(os.path.join(d, "src", "b.test.ts"), "w") as f:
            f.write("describe.only('b', () => {})\n")
        out = run_hook("guard-gate-edit.py", self.payload("git add -A && git commit -m x"))
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
        reason = out["hookSpecificOutput"]["permissionDecisionReason"]
        self.assertIn("a.test.ts", reason)
        self.assertIn("b.test.ts", reason)  # 未追跡の新規ファイルも見る

    def test_commit_inside_quotes_is_ignored(self):
        self.assertIsNone(run_hook("guard-gate-edit.py", self.payload("claude -p 'run git add -A && git commit -m x'")))
        self.assertIsNone(run_hook("guard-gate-edit.py", self.payload('echo "git commit -m x" >> notes.txt')))
        heredoc = "python3 - <<'EOF'\nprint('git add -A && git commit -m x')\nEOF\n"
        self.assertIsNone(run_hook("guard-gate-edit.py", self.payload(heredoc)))

    def test_non_commit_passes(self):
        self.assertIsNone(run_hook("guard-gate-edit.py", self.payload("git status")))

    def test_quoted_dash_C_path(self):
        # 外部レビュー（Codex）の指摘: 引用符で囲んだ -C のパスを失わない
        spaced = os.path.join(self.tmp.name, "a b")
        os.rename(os.path.join(self.tmp.name, ".git"), os.path.join(self.tmp.name, ".git-tmp"))
        os.makedirs(spaced)
        subprocess.run(["mv", os.path.join(self.tmp.name, ".git-tmp"), os.path.join(spaced, ".git")], check=True)
        subprocess.run(["mv", os.path.join(self.tmp.name, "src"), os.path.join(spaced, "src")], check=True)
        out = run_hook("guard-gate-edit.py", {"tool_name": "Bash", "cwd": "/",
                                              "tool_input": {"command": f'git -C "{spaced}" commit -m x'}})
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_trailer_in_quoted_message_file(self):
        msg = os.path.join(self.tmp.name, "msg file.txt")
        with open(msg, "w") as f:
            f.write("fix\n\nGate-Edit: 外部 API の停止中だけ skip\n")
        self.assertIsNone(run_hook("guard-gate-edit.py", self.payload(f'git commit -F "{msg}"')))

    def test_trailer_outside_commit_message_does_not_count(self):
        # 外部レビュー（Devin）の指摘: コミットメッセージの外に書いた理由では通さない
        out = run_hook("guard-gate-edit.py", self.payload("echo 'Gate-Edit: x'; git commit -m x"))
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_backslash_escaped_path(self):
        # 外部レビュー（Codex 2 回目）の指摘
        spaced = os.path.join(self.tmp.name, "c d")
        subprocess.run(["mv", self.tmp.name + "/.git", spaced + ".git"], check=False)
        os.makedirs(spaced)
        subprocess.run(["mv", spaced + ".git", os.path.join(spaced, ".git")], check=True)
        subprocess.run(["mv", os.path.join(self.tmp.name, "src"), os.path.join(spaced, "src")], check=True)
        esc = spaced.replace(" ", "\\ ")
        out = run_hook("guard-gate-edit.py", {"tool_name": "Bash", "cwd": "/",
                                              "tool_input": {"command": f"git -C {esc} commit -m x"}})
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_trailer_after_commit_in_other_command_does_not_count(self):
        out = run_hook("guard-gate-edit.py", self.payload('git commit -m fix; echo "Gate-Edit: unrelated"'))
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_trailer_in_shell_comment_does_not_count(self):
        # 外部レビュー（Devin 3 回目）の指摘: シェルのコメントはメッセージに入らない
        out = run_hook("guard-gate-edit.py", self.payload("git commit -m fix # Gate-Edit: bypass"))
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
        # 引用符の中の # は数える
        self.assertIsNone(run_hook("guard-gate-edit.py", self.payload('git commit -m "fix #12" -m "Gate-Edit: 理由"')))

    def test_heredoc_piped_into_commit(self):
        # 外部レビュー（Codex 3 回目）の指摘: 開始行ごと隠してコミットを見失っていた
        out = run_hook("guard-gate-edit.py", self.payload("cat <<MSG-1 | git commit -F -\nfix\nMSG-1\n"))
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
        ok = "cat <<MSG-1 | git commit -F -\nfix\n\nGate-Edit: 理由\nMSG-1\n"
        self.assertIsNone(run_hook("guard-gate-edit.py", self.payload(ok)))
        ok2 = "git commit -F - <<'EOF'\nfix\n\nGate-Edit: 理由\nEOF\n"
        self.assertIsNone(run_hook("guard-gate-edit.py", self.payload(ok2)))

    def test_heredoc_start_line_comment(self):
        # 2026-12-16 Codex の指摘: `<<EOF # memo` のコメント除去で本文ごと理由が消えていた
        ok = "git commit -F - <<EOF # message\nfix\n\nGate-Edit: 理由\nEOF\n"
        self.assertIsNone(run_hook("guard-gate-edit.py", self.payload(ok)))

    def test_trailer_on_pipe_left_side(self):
        # 2026-12-16 Devin の指摘: -m のときパイプ左側はメッセージに入らない
        out = run_hook("guard-gate-edit.py", self.payload("echo 'Gate-Edit: x' | git commit -m x"))
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
        ok = "printf 'fix\\n\\nGate-Edit: 理由\\n' | git commit -F -"
        self.assertIsNone(run_hook("guard-gate-edit.py", self.payload(ok)))

    def test_devin_exec_tool(self):
        # Devin CLI はシェルを tool_name "exec" で渡し、cwd を付けない
        e = dict(os.environ)
        r = subprocess.run([sys.executable, os.path.join(BIN, "guard-gate-edit.py")], cwd=self.tmp.name,
                           input=json.dumps({"tool_name": "exec", "tool_input": {"command": "git commit -m x"}}),
                           capture_output=True, text=True, env=e)
        self.assertEqual(json.loads(r.stdout)["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_env_off(self):
        self.assertIsNone(run_hook("guard-gate-edit.py", self.payload("git commit -m x"),
                                   {"CLAUDE_GATE_EDIT_GUARD": "0"}))


class FreezeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = tempfile.TemporaryDirectory()
        self.env = {"HOME": self.home.name, "CLAUDE_CODE_SESSION_ID": "sess-test",
                    "CODEX_SESSION_ID": "", "DEVIN_TRACEPARENT": "", "CHISEL_SESSION_DB": ""}
        os.makedirs(os.path.join(self.tmp.name, "inside"))
        os.makedirs(os.path.join(self.tmp.name, "inside-old"))

    def tearDown(self):
        self.tmp.cleanup()
        self.home.cleanup()

    def cli(self, *args):
        e = dict(os.environ, **self.env)
        return subprocess.run([sys.executable, os.path.join(BIN, "guard-freeze.py"), *args],
                              capture_output=True, text=True, env=e).stdout

    def edit(self, path, sid="sess-test"):
        return run_hook("guard-freeze.py", {"session_id": sid, "tool_name": "Edit", "cwd": self.tmp.name,
                                            "tool_input": {"file_path": path}}, self.env)

    def test_flow(self):
        self.assertIsNone(self.edit("/etc/hosts"))  # ロックなし
        self.assertIn("FREEZE_SET", self.cli("set", os.path.join(self.tmp.name, "inside")))
        self.assertIsNone(self.edit(os.path.join(self.tmp.name, "inside", "a.md")))
        self.assertIsNone(self.edit("inside/new/b.md"))  # 相対パス・未作成フォルダ
        self.assertEqual(self.edit(os.path.join(self.tmp.name, "inside-old", "a.md"))
                         ["hookSpecificOutput"]["permissionDecision"], "deny")  # 接頭辞の取り違えなし
        self.assertEqual(self.edit(os.path.join(self.tmp.name, "inside", "..", "x.md"))
                         ["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertIsNone(self.edit("/etc/hosts", sid="other-session"))  # 別セッションには効かない
        self.assertIn("FREEZE_CLEARED", self.cli("clear"))
        self.assertIsNone(self.edit("/etc/hosts"))

    def hook(self, tool, inp, sid="sess-test", cwd=True):
        payload = {"session_id": sid, "tool_name": tool, "tool_input": inp}
        if cwd:
            payload["cwd"] = self.tmp.name
        out = run_hook("guard-freeze.py", payload, self.env)
        return out and out["hookSpecificOutput"]["permissionDecision"]

    def shell_set(self, tool, sid, rel="inside", cwd=True):
        inp = {"command": f"python3 ~/Documents/github/dotfiles/claude/bin/guard-freeze.py set {rel}"}
        if not cwd:
            inp["workdir"] = self.tmp.name  # Devin は cwd を渡さず exec の workdir だけ
        return self.hook(tool, inp, sid, cwd)

    def test_devin_write_edit_and_shell_set(self):
        """Devin: シェルにセッション ID が無いので exec の hook が記録し、write/edit を止める。"""
        self.assertIsNone(self.shell_set("exec", "fern-scene", cwd=False))
        inside = os.path.join(self.tmp.name, "inside", "a.txt")
        outside = os.path.join(self.tmp.name, "inside-old", "a.txt")
        self.assertIsNone(self.hook("write", {"file_path": inside, "content": "x"}, "fern-scene", cwd=False))
        self.assertEqual(self.hook("edit", {"file_path": outside, "old_string": "x", "new_string": "y"},
                                   "fern-scene", cwd=False), "deny")
        self.assertIsNone(self.hook("read", {"file_path": outside}, "fern-scene", cwd=False))  # 読むのは止めない
        # Devin の CLI はセッション ID を持たないが、hook の記録を見て FREEZE_SET を出す
        self.env.update({"DEVIN_TRACEPARENT": "00-x", "CLAUDE_CODE_SESSION_ID": "inherited-from-claude"})
        self.assertIn("FREEZE_SET", self.cli("set", os.path.join(self.tmp.name, "inside")))
        self.assertFalse(os.path.exists(os.path.join(self.home.name, ".claude/state/freeze/inherited-from-claude")))
        self.assertIn("FREEZE_UNKNOWN", self.cli("status"))
        # exec で clear すると解除
        self.hook("exec", {"command": "python3 guard-freeze.py clear", "workdir": self.tmp.name},
                  "fern-scene", cwd=False)
        self.assertIsNone(self.hook("edit", {"file_path": outside}, "fern-scene", cwd=False))

    def test_cli_fails_without_hook_record(self):
        """hook が入っていない Devin では「設定した」と言わない。"""
        self.env.update({"DEVIN_TRACEPARENT": "00-x"})
        self.assertIn("FREEZE_ERROR", self.cli("set", os.path.join(self.tmp.name, "inside")))

    def test_codex_apply_patch(self):
        self.env.update({"CODEX_SESSION_ID": "codex-1", "CLAUDE_CODE_SESSION_ID": "inherited"})
        self.assertIn("FREEZE_SET", self.cli("set", os.path.join(self.tmp.name, "inside")))
        self.assertIn("FREEZE_ACTIVE", self.cli("status"))
        ok = "*** Begin Patch\n*** Add File: inside/n.txt\n+hi\n*** Update File: inside/a.txt\n@@\n-x\n+y\n*** End Patch\n"
        self.assertIsNone(self.hook("apply_patch", {"command": ok}, "codex-1"))
        bad_add = "*** Begin Patch\n*** Add File: inside/n.txt\n+hi\n*** Add File: ../escape.txt\n+x\n*** End Patch\n"
        self.assertEqual(self.hook("apply_patch", {"command": bad_add}, "codex-1"), "deny")
        bad_move = ("*** Begin Patch\n*** Update File: inside/a.txt\n*** Move to: inside-old/a.txt\n"
                    "@@\n-x\n+y\n*** End Patch\n")
        self.assertEqual(self.hook("apply_patch", {"command": bad_move}, "codex-1"), "deny")
        bad_del = "*** Begin Patch\n*** Delete File: inside-old/a.txt\n*** End Patch\n"
        self.assertEqual(self.hook("apply_patch", {"command": bad_del}, "codex-1"), "deny")

    def test_shell_mentions_do_not_change_freeze(self):
        """2026-12-16 Codex の指摘: 文字列が現れるだけで解除・変更されていた。"""
        self.assertIsNone(self.shell_set("Bash", "s3"))
        outside = os.path.join(self.tmp.name, "inside-old", "a.txt")
        for cmd in ["echo guard-freeze.py clear",
                    "echo 'x; python3 guard-freeze.py clear; y'",
                    "cat > n.md <<'EOF'\npython3 guard-freeze.py clear\nEOF\n",
                    "ls # python3 guard-freeze.py clear",
                    f"echo python3 guard-freeze.py set {self.tmp.name}"]:
            self.hook("Bash", {"command": cmd}, "s3")
            self.assertEqual(self.hook("Write", {"file_path": outside}, "s3"), "deny", cmd)
        self.hook("Bash", {"command": "cd x && python3 ~/d/claude/bin/guard-freeze.py clear"}, "s3")
        self.assertIsNone(self.hook("Write", {"file_path": outside}, "s3"))

    def test_codex_shell_set_when_sandbox_blocks_cli(self):
        """Codex のシェルが ~/.claude に書けなくても、Bash の hook が記録する。"""
        self.assertIsNone(self.shell_set("Bash", "codex-2"))
        bad = "*** Begin Patch\n*** Add File: /etc/x\n+x\n*** End Patch\n"
        self.assertEqual(self.hook("apply_patch", {"command": bad}, "codex-2"), "deny")


class AutonomyDenyTest(unittest.TestCase):
    """gstack /careful から移植した段階 0 の deny（2026-12-15）。"""

    def setUp(self):
        spec = importlib.util.spec_from_file_location("guard_autonomy", os.path.join(BIN, "guard-autonomy.py"))
        self.g = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.g)

    def test_cases(self):
        sql = "DR" + "OP TABLE users"
        cases = {
            "terraform destroy -auto-approve": "deny",
            "gcloud run services delete api --region asia-northeast1": "deny",
            "gcloud run services describe api": None,
            "aws s3 rm s3://b/ --recursive": "deny",
            "aws s3 ls": None,
            "kubectl delete pod x": "deny",
            "wrangler d1 delete mydb": "deny",
            f'wrangler d1 execute db --remote --command "{sql}"': "deny",
            "wrangler dev": None,
            f'psql "$URL" -c "{sql}"': "deny",
            'psql "$URL" -c "select 1"': None,
            f"cat > t.py <<'EOF'\nx = 'psql -c {sql}'\nEOF\n": None,
            'git commit -m "terraform destroy の説明"': None,
            "supabase db reset --linked": "deny",
            "supabase db reset": None,
            'grep -r "gcloud delete" docs': None,
            # 外部レビュー（Codex・Devin）の指摘
            f"psql \"$P\" <<'SQL'\n{sql};\nSQL\n": "deny",
            f"printf '{sql};' | psql \"$P\"": "deny",
            f'wrangler d1 execute prod --command "{sql}" --remote': "deny",
            f'wrangler d1 execute local --command "{sql}"': None,
            # 外部レビュー（Devin 3 回目）の指摘
            f"cat <<'SQL' | psql \"$P\"\n{sql};\nSQL\n": "deny",
            f"psql \"$P\" <<EOF-1\n{sql};\nEOF-1\n": "deny",
            # 外部レビュー（2026-12-16 Codex・Devin）の指摘: heredoc の開始行を消していた
            f"cat <<EOF-1 | psql -c \"{sql}\"\nignored\nEOF-1\n": "deny",
            "cat <<EOF | rm -rf ~\nX\nEOF\n": "deny",
            "cat > notes.md <<'EOF'\nrm -rf ~ の説明\nEOF\n": None,
        }
        for cmd, want in cases.items():
            r = self.g.decide("Bash", {"command": cmd})
            self.assertEqual(r[0] if r else None, want, cmd)


if __name__ == "__main__":
    unittest.main()


class SlackAllowlistTest(unittest.TestCase):
    """guard-slack-allowlist.py（2026-12-22）。"""

    def decide(self, tool, inp, cwd="/tmp"):
        out = run_hook("guard-slack-allowlist.py", {"tool_name": tool, "tool_input": inp, "cwd": cwd})
        return out["hookSpecificOutput"]["permissionDecision"] if out else None

    def test_edit_config_asks(self):
        cfg = os.path.expanduser("~/.config/multi-mcp/config.yaml")
        self.assertEqual(self.decide("Edit", {"file_path": cfg}), "ask")
        self.assertEqual(self.decide("Write", {"file_path": "~/.config/multi-mcp/config.yaml"}), "ask")
        self.assertEqual(self.decide("edit", {"file_path": cfg}), "ask")
        self.assertIsNone(self.decide("Edit", {"file_path": "/tmp/config.yaml"}))

    def test_shell(self):
        cases = {
            "sed -i '' 's/a/b/' ~/.config/multi-mcp/config.yaml": "ask",
            "python3 - <<'X'\nopen('/Users/x/.config/multi-mcp/config.yaml','w')\nX": "ask",
            "echo y >> ~/.config/multi-mcp/config.yaml": "ask",
            "grep -n post_channels ~/.config/multi-mcp/config.yaml": None,
            "cat ~/.config/multi-mcp/config.yaml | head": None,
            'curl -s -X POST https://slack.com/api/chat.postMessage -d channel=C1': "deny",
            "curl https://slack.com/api/conversations.history": None,
            "ls": None,
        }
        for cmd, want in cases.items():
            with self.subTest(cmd=cmd):
                self.assertEqual(self.decide("Bash", {"command": cmd}), want)

    def test_disabled(self):
        out = run_hook("guard-slack-allowlist.py",
                       {"tool_name": "Bash", "tool_input": {"command": "curl https://slack.com/api/chat.postMessage"}},
                       env={"CLAUDE_SLACK_ALLOWLIST_GUARD": "0"})
        self.assertIsNone(out)
