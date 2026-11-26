"""Testes dos hooks e do flowctl. Rodar: python3 -m unittest discover -s plugins/flow/tests"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOOKS = os.path.join(ROOT, "hooks")
FLOWCTL = os.path.join(ROOT, "scripts", "flowctl.py")


def run_hook(name, payload, env=None):
    p = subprocess.run([sys.executable, os.path.join(HOOKS, name)], input=json.dumps(payload),
                       capture_output=True, text=True, env={**os.environ, **(env or {})})
    return p


def denied(payload):
    out = run_hook("guard-bash.py", payload).stdout.strip()
    return bool(out) and json.loads(out)["hookSpecificOutput"]["permissionDecision"] == "deny"


def write(path, text, mode="w"):
    with open(path, mode, encoding="utf-8") as fh:
        fh.write(text)


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def git_repo(branch="feat/1-x"):
    d = tempfile.mkdtemp()
    sh = lambda *a: subprocess.run(["git", *a], cwd=d, check=True, capture_output=True)
    sh("init", "-q", "-b", "main")
    sh("config", "user.email", "t@t")
    sh("config", "user.name", "t")
    write(os.path.join(d, "a.txt"), "a\n")
    sh("add", ".")
    sh("commit", "-qm", "init")
    if branch != "main":
        sh("checkout", "-qb", branch)
    return d


class GuardBash(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.repo = git_repo()
        cls.repo_main = git_repo("main")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.repo)
        shutil.rmtree(cls.repo_main)

    def sub(self, cmd, cwd=None):
        return denied({"tool_input": {"command": cmd}, "agent_id": "x", "cwd": cwd or self.repo})

    def main_(self, cmd, cwd=None):
        return denied({"tool_input": {"command": cmd}, "cwd": cwd or self.repo})

    def test_coauthor(self):
        self.assertTrue(self.main_('git commit -m "x\n\nCo-Authored-By: Bot <b@b>"'))
        self.assertTrue(self.main_("git -C /r commit -m 'x' --trailer 'Co-authored-by: a'"))
        self.assertFalse(self.main_('git commit -m "fix: coautoria"'))

    def test_branch_named_like_main_is_allowed(self):
        self.assertFalse(self.sub("git push -u origin feat/1-main"))
        self.assertFalse(self.sub("git push origin fix/12-remove-main"))
        self.assertFalse(self.sub("git push origin feat/1-x:feat/1-x"))

    def test_subagent_push_default(self):
        self.assertTrue(self.sub("git push origin main"))
        self.assertTrue(self.sub("git push origin HEAD:main"))
        self.assertTrue(self.sub("git push origin feat/1-x:refs/heads/master"))
        self.assertTrue(self.sub("cd /x && git push origin main"))
        self.assertTrue(self.sub("git push", cwd=self.repo_main))
        self.assertTrue(self.sub("git push origin HEAD", cwd=self.repo_main))
        self.assertFalse(self.sub("git push", cwd=self.repo))

    def test_main_session_push_default_allowed(self):
        self.assertFalse(self.main_("git push origin main"))

    def test_force_default_everywhere(self):
        for c in ("git push -f origin main", "git push --force origin main",
                  "git push --force-with-lease origin main", "git push -uf origin main",
                  "git push origin +main", "git push origin +HEAD:main"):
            self.assertTrue(self.main_(c), c)
        self.assertFalse(self.main_("git push -f origin feat/1-x"))
        self.assertFalse(self.main_("git push --follow-tags origin main"))

    def test_subagent_merge(self):
        self.assertTrue(self.sub("gh pr merge 12 --squash"))
        self.assertTrue(self.sub("gh api -X PUT repos/o/r/pulls/12/merge"))
        self.assertTrue(self.sub("gh api graphql -f query='mutation{mergePullRequest(input:{})}'"))
        self.assertFalse(self.main_("gh pr merge 12 --squash"))
        self.assertFalse(self.sub("gh pr view 12 --json state"))

    def test_subagent_flowctl_merge(self):
        self.assertTrue(self.sub("/x/scripts/flowctl.py merge 7"))
        self.assertTrue(self.sub("python3 /x/scripts/flowctl.py merge 7 pr=3"))
        self.assertFalse(self.main_("/x/scripts/flowctl.py merge 7"))
        self.assertFalse(self.sub("/x/scripts/flowctl.py qapart 7 merge sha=abc"))

    def test_subagent_issue_close(self):
        self.assertTrue(self.sub("gh issue close 5"))
        self.assertTrue(self.sub("gh api -X PATCH repos/o/r/issues/5 -f state=closed"))
        self.assertFalse(self.sub("gh issue comment 5 --body 'x'"))
        self.assertFalse(self.main_("gh issue close 5"))

    def test_garbage(self):
        p = subprocess.run([sys.executable, os.path.join(HOOKS, "guard-bash.py")], input="nope",
                           capture_output=True, text=True)
        self.assertEqual(p.returncode, 0)
        self.assertEqual(p.stdout, "")


class VerdictGuard(unittest.TestCase):
    def transcript(self, first_user, last_assistant):
        f = tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False)
        f.write(json.dumps({"type": "user", "message": {"content": first_user}}) + "\n")
        f.write(json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": last_assistant}]}}) + "\n")
        f.close()
        self.addCleanup(os.remove, f.name)
        return f.name

    def rc(self, agent_type, first, last):
        return run_hook("verdict-guard.py", {"agent_type": agent_type,
                                             "transcript_path": self.transcript(first, last)}).returncode

    def test_qa(self):
        self.assertEqual(self.rc("flow:qa", "x", "report\nVERIFY:PASS"), 0)
        self.assertEqual(self.rc("flow:qa", "x", "VERIFY:BLOCKED no-criteria"), 0)
        self.assertEqual(self.rc("flow:qa", "x", "VERIFY:PASS\nobrigado"), 2)

    def test_implementer_and_spec(self):
        self.assertEqual(self.rc("flow:implementer", "x", "PR: https://github.com/o/r/pull/3"), 0)
        self.assertEqual(self.rc("flow:spec", "x", "ISSUE:42"), 0)
        self.assertEqual(self.rc("flow:spec", "x", "abri a issue"), 2)
        self.assertEqual(self.rc("flow:implementer", "x", "SLICE:DONE feat/x--p1 abc123"), 0)
        self.assertEqual(self.rc("flow:implementer", "x", "CONTRACT:DONE feat/x--p0 abc123"), 0)
        self.assertEqual(self.rc("flow:spec", "x", "ASK: posso?"), 2)

    def test_bridge_and_parts(self):
        self.assertEqual(self.rc("flow:qa", "x", "QAPART:FAIL q1"), 0)
        self.assertEqual(self.rc("flow:qa", "x", "ASK: o atraso de 20s no fixture e intencional?"), 0)
        self.assertEqual(self.rc("flow:qa", "x", "detalhes\nANSWER: o log completo esta acima"), 0)
        self.assertEqual(self.rc("flow:implementer", "x", "ASK: qual o comando exato?"), 0)
        self.assertEqual(self.rc("flow:qa", "x", "ASK:"), 2)

    def test_wait_line_live_mode(self):
        self.assertEqual(self.rc("flow:qa", "x", "FAIL rows enviadas\nWAIT: impl:p1 correcao do C4"), 0)
        self.assertEqual(self.rc("flow:implementer", "x", "WAIT: qa:q1 reteste"), 0)
        self.assertEqual(self.rc("flow:qa", "x", "WAIT:"), 2)
        self.assertEqual(self.rc("flow:spec", "x", "WAIT: x y"), 2)

    def test_fallback_detection(self):
        self.assertEqual(self.rc("", "Arguments for the verify skill: `3 --auto`", "sem linha"), 2)
        self.assertEqual(self.rc("general-purpose", "compare flow:qa com outro QA", "sem linha"), 0)

    def test_stop_hook_active(self):
        p = run_hook("verdict-guard.py", {"agent_type": "flow:qa", "stop_hook_active": True,
                                          "transcript_path": self.transcript("x", "nada")})
        self.assertEqual(p.returncode, 0)


def find_biome():
    for d in (os.environ.get("BIOME_BIN"), shutil.which("biome")):
        if d and os.access(d, os.X_OK):
            return d
    return None


@unittest.skipUnless(find_biome(), "biome nao encontrado (defina BIOME_BIN)")
class BiomeOnEdit(unittest.TestCase):
    def setUp(self):
        self.d = git_repo("main")
        os.makedirs(os.path.join(self.d, "node_modules", ".bin"))
        os.symlink(find_biome(), os.path.join(self.d, "node_modules", ".bin", "biome"))
        write(os.path.join(self.d, "biome.json"), '{"formatter":{"enabled":false}}')
        self.f = os.path.join(self.d, "x.ts")
        write(self.f, "debugger\nexport const a = 1\n")
        subprocess.run(["git", "add", "x.ts", "biome.json"], cwd=self.d, check=True)
        subprocess.run(["git", "commit", "-qm", "base"], cwd=self.d, check=True)
        self.addCleanup(shutil.rmtree, self.d)

    def hook(self):
        return run_hook("biome-on-edit.py", {"tool_name": "Edit", "tool_input": {"file_path": self.f}})

    def test_old_debt_is_silent(self):
        write(self.f, "export const b = 2\n", "a")
        self.assertEqual(self.hook().returncode, 0)

    def test_new_error_reported(self):
        write(self.f, "debugger\n", "a")
        p = self.hook()
        self.assertEqual(p.returncode, 2)
        self.assertIn("noDebugger", p.stderr)
        self.assertIn(":3:", p.stderr)
        self.assertNotIn(":1:", p.stderr)

    def test_untracked_reports_all(self):
        g = os.path.join(self.d, "y.ts")
        write(g, "debugger\n")
        p = run_hook("biome-on-edit.py", {"tool_name": "Write", "tool_input": {"file_path": g}})
        self.assertEqual(p.returncode, 2)


class FlowCtl(unittest.TestCase):
    def setUp(self):
        self.state = tempfile.mkdtemp()
        self.repo = git_repo("main")
        self.addCleanup(shutil.rmtree, self.state)
        self.addCleanup(shutil.rmtree, self.repo)

    def fc(self, *args, check=True):
        p = subprocess.run([sys.executable, FLOWCTL, *args], capture_output=True, text=True, cwd=self.repo,
                           env={**os.environ, "FLOW_STATE_DIR": self.state})
        if check and p.returncode != 0:
            self.fail(f"flowctl {args} -> {p.returncode}: {p.stderr}")
        return p

    def test_slots_are_distinct_and_released(self):
        self.fc("init", "10")
        self.fc("init", "11")
        e10 = dict(l.split("=", 1) for l in self.fc("env", "10").stdout.split())
        e11 = dict(l.split("=", 1) for l in self.fc("env", "11").stdout.split())
        self.assertNotEqual(e10["FLOW_PORT_API"], e11["FLOW_PORT_API"])
        self.assertNotEqual(e10["FLOW_TMP"], e11["FLOW_TMP"])
        self.assertTrue(os.path.isdir(e10["FLOW_TMP"]))
        self.fc("done", "10", "ready")
        self.assertNotEqual(self.fc("env", "10", check=False).returncode, 0)
        self.fc("init", "12")
        e12 = dict(l.split("=", 1) for l in self.fc("env", "12").stdout.split())
        self.assertEqual(e12["FLOW_PORT_API"], e10["FLOW_PORT_API"])
        self.assertNotEqual(self.fc("done", "12", "qa", check=False).returncode, 0)

    def test_set_get_ls(self):
        self.fc("init", "7", "stage=implement")
        self.fc("set", "7", "round=2", "pr=https://github.com/o/r/pull/9")
        self.assertEqual(self.fc("get", "7", "round").stdout.strip(), "2")
        self.assertIn("#7", self.fc("ls").stdout)

    def test_overlap(self):
        self.fc("init", "1", "stage=implement")
        self.fc("init", "2", "stage=queued")
        self.fc("files", "1", "apps/api/src/a.ts:12", "apps/api/src/b.ts")
        self.fc("files", "2", "`apps/api/src/b.ts`", "apps/web/c.tsx")
        p = self.fc("overlap", "2", check=False)
        self.assertEqual(p.returncode, 1)
        self.assertIn("#1", p.stdout)
        self.assertEqual(self.fc("overlap", "1", check=False).returncode, 0)  # #2 so na fila

    def test_locked_serializes(self):
        marker = os.path.join(self.state, "m")
        cmd = (f"import time\nwith open('{marker}','a') as f: f.write('s')\ntime.sleep(0.6)\n"
               f"with open('{marker}','a') as f: f.write('e')")
        env = {**os.environ, "FLOW_STATE_DIR": self.state}
        procs = [subprocess.Popen([sys.executable, FLOWCTL, "locked", "testdb", "--", sys.executable, "-c", cmd],
                                  cwd=self.repo, env=env, stderr=subprocess.DEVNULL) for _ in range(2)]
        self.assertEqual([p.wait() for p in procs], [0, 0])
        self.assertEqual(read(marker), "sese")

    def test_locked_exit_code(self):
        self.assertEqual(self.fc("locked", "x", "--", "false", check=False).returncode, 1)

    def test_qaenv_without_recipe(self):
        self.assertEqual(self.fc("qa-env", "recipe", check=False).returncode, 1)
        self.fc("init", "8")
        self.assertEqual(self.fc("qa-env", "8", "show", check=False).returncode, 1)
        self.assertEqual(self.fc("qa-env", "8", "up", "branch=x", check=False).returncode, 1)

    # ---- modo vivo (--realtime)
    def test_slice_check_shared_hint(self):
        self.fc("init", "30", "stage=implement")
        self.fc("slice", "30", "set", "p1", "role=part", "paths=packages/a/,package.json", "criteria=C1")
        self.fc("slice", "30", "set", "p2", "role=part", "paths=packages/b/", "criteria=C2")
        p = self.fc("slice", "30", "check", check=False)
        self.assertEqual(p.returncode, 1)
        self.assertNotIn("NameError", p.stderr)
        self.assertIn("arquivo compartilhado", p.stdout)
        self.fc("set", "30", "live=1")  # contrato ja repartiu os compartilhados em regioes
        self.assertEqual(self.fc("slice", "30", "check", check=False).returncode, 0)

    def test_busy_waiting_and_capacity(self):
        self.fc("init", "31", "stage=implement")
        self.fc("init", "32", "stage=qa")
        self.fc("busy", "31", "add", "impl:p1")
        self.fc("busy", "31", "add", "qa:q1")
        self.fc("busy", "31", "add", "qa:q1")  # idempotente
        self.fc("busy", "32", "add", "impl")
        self.assertEqual(self.fc("get", "31", "busy").stdout.strip(), "impl:p1,qa:q1")
        self.assertEqual(self.fc("capacity", "--max", "4").stdout.split()[1], "3/4")
        self.assertEqual(self.fc("capacity", "--max", "3", check=False).returncode, 1)
        self.fc("busy", "31", "rm", "qa:q1")  # repouso nao conta
        self.assertEqual(self.fc("capacity", "--max", "3", check=False).returncode, 0)
        self.fc("set", "31", "busy=impl,qa:q1")
        self.assertEqual(self.fc("busy", "31", "ls").stdout.strip(), "impl,qa:q1")

    def test_busy_in_office_events(self):
        open(os.path.join(self.state, "run-live.on"), "w").close()
        self.fc("init", "33")
        self.fc("set", "33", "busy=impl,qa:q1")
        last = [json.loads(l) for l in read(os.path.join(self.state, "run-live.jsonl")).splitlines()][-1]
        self.assertEqual(last["busy"], ["impl", "qa:q1"])

    def test_heavy_semaphore(self):
        marker = os.path.join(self.state, "h")
        cmd = (f"import time\nopen('{marker}','a').write('s')\ntime.sleep(0.7)\nopen('{marker}','a').write('e')")
        env = {**os.environ, "FLOW_STATE_DIR": self.state, "FLOW_HEAVY_SLOTS": "1"}
        procs = [subprocess.Popen([sys.executable, FLOWCTL, "heavy", "--", sys.executable, "-c", cmd],
                                  cwd=self.repo, env=env, stderr=subprocess.DEVNULL) for _ in range(3)]
        self.assertEqual([p.wait() for p in procs], [0, 0, 0])
        self.assertEqual(read(marker), "se" * 3)

    def test_heavy_two_slots_run_together_and_exit_code(self):
        marker = os.path.join(self.state, "h2")
        cmd = (f"import time\nopen('{marker}','a').write('s')\ntime.sleep(0.7)\nopen('{marker}','a').write('e')")
        env = {**os.environ, "FLOW_STATE_DIR": self.state, "FLOW_HEAVY_SLOTS": "2"}
        procs = [subprocess.Popen([sys.executable, FLOWCTL, "heavy", "--", sys.executable, "-c", cmd],
                                  cwd=self.repo, env=env, stderr=subprocess.DEVNULL) for _ in range(2)]
        [p.wait() for p in procs]
        self.assertEqual(read(marker), "ssee")
        self.assertEqual(self.fc("heavy", "--", "false", check=False).returncode, 1)

    def test_heavy_marks_waiting(self):
        self.fc("init", "34", "stage=implement")
        env = {**os.environ, "FLOW_STATE_DIR": self.state, "FLOW_HEAVY_SLOTS": "1", "FLOW_ISSUE": "34"}
        holder = subprocess.Popen([sys.executable, FLOWCTL, "heavy", "--", "sleep", "2.5"], cwd=self.repo, env=env,
                                  stderr=subprocess.DEVNULL)
        import time
        time.sleep(0.6)
        waiter = subprocess.Popen([sys.executable, FLOWCTL, "heavy", "--as", "impl:p1", "--", "true"], cwd=self.repo,
                                  env=env, stderr=subprocess.DEVNULL)
        time.sleep(2.0)
        self.assertEqual(self.fc("get", "34", "waiting").stdout.strip(), "impl:p1")
        self.assertEqual([holder.wait(), waiter.wait()], [0, 0])
        self.assertEqual(self.fc("get", "34", "waiting").stdout.strip(), "")

    def _git(self, *a):
        return subprocess.run(["git", *a], cwd=self.repo, check=True, capture_output=True, text=True).stdout.strip()

    def test_slice_regions(self):
        r = self.repo
        os.makedirs(os.path.join(r, "pkg", "a"))
        os.makedirs(os.path.join(r, "pkg", "b"))
        gap = "\n".join(f"// ---- {i}" for i in range(3))
        write(os.path.join(r, "dict.ts"), f"// @flow-part p1 begin\n// @flow-part p1 end\n{gap}\n// @flow-part p2 begin\n// @flow-part p2 end\n")
        write(os.path.join(r, "pkg", "a", "x.ts"), "a\n")
        self._git("add", ".")
        self._git("commit", "-qm", "contract")
        base = self._git("rev-parse", "HEAD")
        self.fc("init", "40", "stage=implement", "branch=feat/40")
        self.fc("slice", "40", "set", "p1", "role=part", "paths=pkg/a/", "criteria=C1")
        self.fc("slice", "40", "set", "p2", "role=part", "paths=pkg/b/", "criteria=C2")
        self._git("checkout", "-qb", "feat/40--p1")
        write(os.path.join(r, "pkg", "a", "x.ts"), "a2\n")
        write(os.path.join(r, "dict.ts"), f"// @flow-part p1 begin\nkey: 'v',\n// @flow-part p1 end\n{gap}\n// @flow-part p2 begin\n// @flow-part p2 end\n")
        self._git("commit", "-qam", "p1")
        ok = self.fc("slice", "40", "regions", "p1", "--base", base, "--branch", "feat/40--p1", check=False)
        self.assertEqual(ok.returncode, 0, ok.stdout)
        self.assertIn("SLICE:REGIONS:OK", ok.stdout)
        # p2 nao pode aceitar esse diff: dict.ts fora da regiao dele, pkg/a fora dos caminhos
        bad = self.fc("slice", "40", "regions", "p2", "--base", base, "--branch", "feat/40--p1", check=False)
        self.assertEqual(bad.returncode, 1)
        self.assertIn("dict.ts", bad.stdout)
        # p1 editando a regiao de p2 e um arquivo solto
        self._git("checkout", "-q", "-b", "feat/40--p1b", base)
        write(os.path.join(r, "dict.ts"), f"// @flow-part p1 begin\n// @flow-part p1 end\n{gap}\n// @flow-part p2 begin\nx\n// @flow-part p2 end\n")
        write(os.path.join(r, "root.ts"), "x\n")
        self._git("add", ".")
        self._git("commit", "-qm", "bad")
        bad = self.fc("slice", "40", "regions", "p1", "--base", base, "--branch", "feat/40--p1b", check=False)
        self.assertEqual(bad.returncode, 1)
        self.assertIn("dict.ts:", bad.stdout)
        self.assertIn("root.ts", bad.stdout)

    def test_regions_lint_gap(self):
        write(os.path.join(self.repo, "d.ts"), "// @flow-part p1 begin\n// @flow-part p1 end\n// @flow-part p2 begin\n// @flow-part p2 end\n")
        self._git("add", ".")
        self._git("commit", "-qm", "d")
        p = self.fc("slice", "1", "regions", "--lint", check=False)
        self.assertEqual(p.returncode, 1)
        self.assertIn("menos de 3 linhas", p.stdout)

    def test_models_follow_definitions(self):
        m = json.loads(self.fc("models").stdout)
        agents = os.path.join(ROOT, "agents")
        for role, f in (("impl", "implementer"), ("qa", "qa"), ("spec", "spec"), ("explorer", "explorer"), ("log-reader", "log-reader")):
            want = [l.split(":", 1)[1].strip() for l in read(os.path.join(agents, f + ".md")).splitlines() if l.startswith("model:")][0]
            self.assertEqual(m[role], want)
        self.assertIn("orchestrator", m)  # da skill run
        self.fc("meta", "set", "model=fable")
        self.assertEqual(json.loads(self.fc("models").stdout)["orchestrator"], "fable")
        self.assertEqual(self.fc("meta", "get", "model").stdout.strip(), "fable")

    def test_agent_helper_announce(self):
        self.fc("init", "35", "stage=implement")
        self.assertEqual(self.fc("agent", "35", "start", "explorer").stdout.strip(), "explorer@haiku")
        self.fc("agent", "35", "start", "impl:p1", "model=sonnet")
        self.assertEqual(self.fc("get", "35", "busy").stdout.strip(), "explorer@haiku,impl:p1@sonnet")
        self.fc("agent", "35", "stop", "explorer")
        self.assertEqual(self.fc("get", "35", "busy").stdout.strip(), "impl:p1@sonnet")

    def test_backlog(self):
        b = os.path.join(self.repo, "backlog.md")
        write(b, "# t\n- [ ] fix: a & b | c\n- [x] fix: feito\n- [ ] feat: novo\n")
        pend = self.fc("backlog", b, "pending").stdout.strip().splitlines()
        self.assertEqual(pend, ["2\tfix\ta & b | c", "4\tfeat\tnovo"])
        self.fc("backlog", b, "mark", "2", "x", "#5, https://github.com/o/r/pull/6")
        self.assertIn("- [x] fix: a & b | c (#5, https://github.com/o/r/pull/6)", read(b))
        self.assertNotEqual(self.fc("backlog", b, "mark", "2", "x", "de novo", check=False).returncode, 0)


class SpecStore(unittest.TestCase):
    """Modo local: o contrato mora em .flow/specs/<N>.md do checkout principal, sem GitHub."""

    def setUp(self):
        self.state = tempfile.mkdtemp()
        self.repo = git_repo("main")
        self.addCleanup(shutil.rmtree, self.state)
        self.addCleanup(shutil.rmtree, self.repo)
        # sem gh no PATH: qualquer chamada ao GitHub falharia o teste
        self.env = {**os.environ, "FLOW_STATE_DIR": self.state, "PATH": "/usr/bin:/bin"}

    def fc(self, *args, stdin=None, cwd=None, check=True):
        p = subprocess.run([sys.executable, FLOWCTL, *args], capture_output=True, text=True,
                           cwd=cwd or self.repo, env=self.env, input=stdin)
        if check and p.returncode != 0:
            self.fail(f"flowctl {args} -> {p.returncode}: {p.stderr}")
        return p

    def new(self, title="Trava de estado", body="## Success criteria\n- [ ] A1 x\n  verify: `y` -> z\n"):
        out = self.fc("spec", "new", "--title", title, "--labels", "enhancement", "--source", "b.md:3", stdin=body)
        return out.stdout.split("\t")[0].split(":")[1]

    def test_init_mode_and_exclude(self):
        self.assertTrue(self.fc("spec", "mode").stdout.startswith("github"))
        self.fc("spec", "init")
        self.assertTrue(self.fc("spec", "mode").stdout.startswith("local"))
        self.assertIn("/.flow/specs/", read(os.path.join(self.repo, ".git", "info", "exclude")))
        self.fc("spec", "init")  # idempotente
        self.assertEqual(read(os.path.join(self.repo, ".git", "info", "exclude")).count("/.flow/specs/"), 1)
        n = self.new()
        st = subprocess.run(["git", "status", "--porcelain"], cwd=self.repo, capture_output=True, text=True).stdout
        self.assertNotIn(".flow", st)
        self.assertEqual(n, "7001")
        self.assertEqual(self.new("Outra"), "7002")

    def test_view_comment_qa_edit_close(self):
        self.fc("spec", "init")
        n = self.new()
        data = json.loads(self.fc("spec", "view", n, "--json").stdout)
        self.assertEqual((data["number"], data["state"], data["local"]), (int(n), "OPEN", True))
        self.assertEqual(data["labels"], [{"name": "enhancement"}])
        self.fc("spec", "comment", n, stdin="decisao: usei X\n")
        self.fc("spec", "comment", n, stdin="## QA report - round 1 @ abc1234\n\n**Verdict: FAIL**\n")
        self.fc("spec", "comment", n, stdin="## QA report - round 2 @ def5678\n\n**Verdict: PASS**\n")
        self.assertEqual(self.fc("spec", "qa", n, "--count").stdout.strip(), "2")
        self.assertIn("round 2 @ def5678", self.fc("spec", "qa", n).stdout)
        self.fc("spec", "edit", n, stdin="## Success criteria\n- [ ] A1 novo\n  verify: `y` -> z\n")
        data = json.loads(self.fc("spec", "view", n, "--json").stdout)
        self.assertIn("A1 novo", data["body"])
        self.assertEqual(len(data["comments"]), 3)  # editar o corpo preserva os comentarios
        self.assertIn("GATE:PASS", self.fc("gate", n).stdout)
        self.fc("spec", "close", n, "entregue")
        self.assertEqual(json.loads(self.fc("spec", "view", n, "--json").stdout)["state"], "CLOSED")
        self.assertIn("issue esta CLOSED", self.fc("gate", n, check=False).stdout)

    def test_ref_and_worktree_reads_main_checkout(self):
        self.fc("spec", "init")
        n = self.new()
        self.assertEqual(self.fc("spec", "ref", n).stdout.strip(), f"Flow-Spec: {n}")
        self.assertEqual(self.fc("spec", "ref", "12").stdout.strip(), "Closes #12")
        self.assertEqual(self.fc("spec", "ref", "12", "--search").stdout.strip(), "#12")
        wt = self.repo + "-wt"
        subprocess.run(["git", "worktree", "add", "-q", "--detach", wt], cwd=self.repo, check=True)
        self.addCleanup(shutil.rmtree, wt, True)
        self.assertFalse(os.path.exists(os.path.join(wt, ".flow")))  # spec nao vai para o worktree
        self.assertIn("Trava de estado", self.fc("spec", "body", n, cwd=wt).stdout + self.fc("spec", "view", n, cwd=wt).stdout)
        self.fc("spec", "comment", n, stdin="do worktree\n", cwd=wt)
        self.assertIn("do worktree", read(os.path.join(self.repo, ".flow", "specs", f"{n}.md")))

    def test_qapart_post_goes_to_local_spec(self):
        self.fc("spec", "init")
        n = self.new()
        self.fc("init", n)
        self.fc("qapart", n, "set", "q1", "criteria=A1")
        part = json.loads(self.fc("qapart", n, "show", "q1").stdout)
        write(part["report_path"], "## Criteria\n| A1 | PASS | ok |\n")
        out = self.fc("qapart", n, "merge", "sha=abc1234", "--post").stdout
        self.assertIn("VERIFY:PASS", out)
        self.assertIn("**Verdict: PASS**", self.fc("spec", "qa", n).stdout)

    def test_subagent_cannot_close_spec(self):
        self.assertTrue(denied({"tool_input": {"command": f"{FLOWCTL} spec close 7001 x"}, "agent_id": "x",
                                "cwd": self.repo}))
        self.assertFalse(denied({"tool_input": {"command": f"{FLOWCTL} spec comment 7001"}, "agent_id": "x",
                                 "cwd": self.repo}))


class LocalBrain(unittest.TestCase):
    """Cerebro local: .flow/brain/ do checkout principal, fora do git, achado tambem de um worktree."""
    BRAIN = os.path.join(ROOT, "scripts", "brain.py")

    def setUp(self):
        self.repo = git_repo("main")
        self.addCleanup(shutil.rmtree, self.repo)
        self.env = {k: v for k, v in os.environ.items() if k != "FLOW_BRAIN_DIR"}

    def br(self, *args, cwd=None):
        return subprocess.run([sys.executable, self.BRAIN, *args], capture_output=True, text=True,
                              cwd=cwd or self.repo, env=self.env)

    def test_local_brain_untracked_and_found_from_worktree(self):
        self.assertTrue(self.br("dir").stdout.startswith("none"))
        self.assertEqual(self.br("init", "--local").returncode, 0)
        local = os.path.join(self.repo, ".flow", "brain")
        self.assertEqual(self.br("dir").stdout.strip(), f"local\t{local}")
        self.assertTrue(os.path.isfile(os.path.join(local, "INDEX.md")))
        self.assertIn("/.flow/brain/", read(os.path.join(self.repo, ".git", "info", "exclude")))
        st = subprocess.run(["git", "status", "--porcelain"], cwd=self.repo, capture_output=True, text=True).stdout
        self.assertEqual(st.strip(), "")
        write(os.path.join(local, "decisions", "x-regra.md"),
              "---\ntype: decision\nsource: spec 7001\nanchors: [a.txt]\nupdated: 2099-01-01\n---\nRegra do desconto unico.\n")
        write(os.path.join(local, "INDEX.md"), read(os.path.join(local, "INDEX.md")) + "\n- [x](decisions/x-regra.md)\n")
        wt = self.repo + "-wt"
        subprocess.run(["git", "worktree", "add", "-q", "--detach", wt], cwd=self.repo, check=True)
        self.addCleanup(shutil.rmtree, wt, True)
        self.assertEqual(self.br("dir", cwd=wt).stdout.strip(), f"local\t{local}")
        self.assertIn("desconto unico", self.br("find", "desconto", cwd=wt).stdout)
        chk = self.br("check", cwd=wt)
        self.assertIn("1 notes, 0 to look at", chk.stdout)

    def test_tracked_brain_wins(self):
        self.br("init", "--local")
        os.makedirs(os.path.join(self.repo, "docs", "brain"))
        self.assertTrue(self.br("dir").stdout.startswith("tracked"))


class Gate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, os.path.join(ROOT, "scripts"))
        import flowctl
        cls.gate = staticmethod(flowctl.gate_body)

    def test_good(self):
        body = ("## Success criteria\n- [ ] A1 salva\n  verify: `curl` -> 201\n"
                "## Open decisions\n- Ordem? Recommended resolution: por data\n")
        self.assertEqual(self.gate(body), ([], []))

    def test_missing_criteria(self):
        problems, _ = self.gate("## Problem\nx\n")
        self.assertTrue(problems)

    def test_unresolved_and_needs_user(self):
        body = ("## Critérios de sucesso\n- [ ] A1 x\n  verify: `y` -> z\n"
                "## Open decisions\n- NEEDS USER: onde redireciona?\n- Cor? Recommended resolution: verde\n")
        problems, _ = self.gate(body)
        self.assertEqual(len(problems), 1)
        self.assertIn("1 decisao", problems[0])

    def test_criteria_without_verify_warns(self):
        problems, warnings = self.gate("## Success criteria\n- [ ] A1 x\n- [ ] A2 y\n  verify: `z` -> ok\n")
        self.assertEqual(problems, [])
        self.assertIn("1 criterio", warnings[0])


if __name__ == "__main__":
    unittest.main()
