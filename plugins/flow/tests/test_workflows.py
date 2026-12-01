"""Testes do orquestrador em modo --workflow: flow-item.js e flow-specs.js com agentes simulados.
Rodar: python3 -m unittest discover -s plugins/flow/tests (precisa de node no PATH)."""
import json
import os
import shutil
import subprocess
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HARNESS = os.path.join(ROOT, "tests", "workflow_harness.mjs")
ITEM = os.path.join(ROOT, "workflows", "flow-item.js")
SPECS = os.path.join(ROOT, "workflows", "flow-specs.js")
ARGS = {"n": 7, "wt": "/tmp/wt/7", "base": "main", "flowctl": "/p/flowctl.py"}


def impl(pr="https://github.com/o/r/pull/9", reply=""):
    return {"outcome": "pr", "verdictLine": f"PR: {pr}", "pr": pr, "replyToQa": reply}


def qa(verdict, failed=(), reason=""):
    line = {"PASS": "VERIFY:PASS", "FAIL": "VERIFY:FAIL"}.get(verdict, f"VERIFY:BLOCKED {reason}")
    return {"verdict": verdict, "verdictLine": line, "reason": reason,
            "failed": [{"id": i, "evidence": e} for i, e in failed], "report": f"## QA report\n**Verdict: {verdict}**"}


@unittest.skipUnless(shutil.which("node"), "node nao encontrado")
class FlowItem(unittest.TestCase):
    def run_wf(self, replies, script=ITEM, args=None):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
            json.dump({"args": args if args is not None else ARGS, "replies": replies}, fh)
        try:
            out = subprocess.run(["node", HARNESS, script, fh.name], capture_output=True, text=True, timeout=30)
        finally:
            os.unlink(fh.name)
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)

    def test_pass_first_round(self):
        r = self.run_wf({"flow:implementer": [impl()], "flow:qa": [qa("PASS")]})
        self.assertEqual(r["result"]["outcome"], "VERIFY:PASS")
        self.assertEqual(r["result"]["pr"], "https://github.com/o/r/pull/9")
        self.assertTrue(all(c["hasSchema"] for c in r["calls"]))

    def test_fail_then_fix_then_pass_carries_reply(self):
        r = self.run_wf({
            "flow:implementer": [impl(), impl(reply="## Reply to QA\n| C2 | fixed in abc123 |")],
            "flow:qa": [qa("FAIL", [("C2", "POST /x -> 500")]), qa("PASS")],
        })
        self.assertEqual(r["result"]["outcome"], "VERIFY:PASS")
        qa2 = [c for c in r["calls"] if c["agentType"] == "flow:qa"][1]
        self.assertIn("fixed in abc123", qa2["prompt"])

    def test_spec_suspect_needs_same_id_and_same_evidence(self):
        r = self.run_wf({
            "flow:implementer": [impl(), impl()],
            "flow:qa": [qa("FAIL", [("C4", "GET /a -> 500")]), qa("FAIL", [("C4", "GET  /a -> 500")])],
        })
        self.assertEqual(r["result"]["outcome"], "VERIFY:BLOCKED spec-suspect: C4")

    def test_same_id_new_evidence_keeps_looping(self):
        r = self.run_wf({
            "flow:implementer": [impl(), impl(), impl()],
            "flow:qa": [qa("FAIL", [("C4", "GET /a -> 500")]), qa("FAIL", [("C4", "GET /a -> 404")]),
                        qa("FAIL", [("C4", "GET /a -> 403")])],
        })
        self.assertEqual(r["result"]["outcome"], "VERIFY:BLOCKED qa-loop-exhausted")
        self.assertEqual(r["result"]["failIds"], ["C4"])

    def test_blocked_and_implementer_skip(self):
        r = self.run_wf({"flow:implementer": [impl()], "flow:qa": [qa("BLOCKED", reason="app nao sobe")]})
        self.assertEqual(r["result"]["outcome"], "VERIFY:BLOCKED app nao sobe")
        r = self.run_wf({"flow:implementer": [{"outcome": "skipped", "verdictLine": "PIPELINE:SKIPPED spec-mismatch",
                                               "reason": "spec-mismatch"}]})
        self.assertEqual(r["result"]["outcome"], "PIPELINE:SKIPPED spec-mismatch")

    def test_question_stops_for_the_user(self):
        r = self.run_wf({"flow:implementer": [{"outcome": "question", "verdictLine": "PIPELINE:SKIPPED question",
                                               "question": "arredondar o desconto para cima ou para baixo?"}]})
        self.assertEqual(r["result"]["outcome"], "NEEDS-USER arredondar o desconto para cima ou para baixo?")
        self.assertEqual(r["result"]["stage"], "implement")
        r = self.run_wf({"flow:implementer": [impl()],
                         "flow:qa": [{"verdict": "QUESTION", "verdictLine": "VERIFY:BLOCKED question",
                                      "failed": [], "question": "qual mensagem o usuario deve ver?"}]})
        self.assertEqual(r["result"]["outcome"], "NEEDS-USER qual mensagem o usuario deve ver?")
        self.assertEqual(r["result"]["stage"], "qa")

    def test_dead_agent(self):
        r = self.run_wf({"flow:implementer": [None]})
        self.assertEqual(r["result"]["outcome"], "PIPELINE:FAILED agent-died")

    def test_missing_args(self):
        r = self.run_wf({}, args={"n": 7})
        self.assertIn("required", r["error"])

    def test_specs_structured(self):
        r = self.run_wf({"flow:spec": [{"verdictLine": "ISSUE:12", "files": ["src/a.ts"]}, None]}, script=SPECS,
                        args=[{"kind": "fix", "description": "botao nao salva"}, {"kind": "feat", "description": "csv"}])
        self.assertEqual(r["result"][0]["line"], "ISSUE:12")
        self.assertEqual(r["result"][0]["files"], ["src/a.ts"])
        self.assertEqual(r["result"][1]["line"], "PIPELINE:FAILED agent-died")
        self.assertEqual([c["agentType"] for c in r["calls"]], ["flow:spec", "flow:spec"])


if __name__ == "__main__":
    unittest.main()
