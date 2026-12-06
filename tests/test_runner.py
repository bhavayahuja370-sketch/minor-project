"""Code Field's Java / C runner. Real compilers are NOT needed: tests swap the
compile/run commands for tiny Python scripts that behave like programs."""
import copy
import os
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app as nova  # noqa: E402
import content  # noqa: E402
import runner  # noqa: E402

HEADERS = {"X-Nova-Runner": "1"}


def program(source, compile_source=None):
    """A fake build_commands: optional 'compiler' script, then the 'program' script."""
    def build(language, folder, code):
        # the real interpreter: a venv's python.exe on Windows is only a launcher process
        py = getattr(sys, "_base_executable", None) or sys.executable
        compile_cmd = [py, "-c", compile_source] if compile_source else None
        return compile_cmd, [py, "-u", "-c", source], os.path.dirname(py)
    return build


class RunnerTests(unittest.TestCase):
    def setUp(self):
        self.client = nova.app.test_client()
        self.patches = [patch("runner.availability", return_value={"java": True, "c": True})]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        for run in list(runner.RUNS.values()):
            run.stop()
        runner.RUNS.clear()

    def start(self, code="x", language="c", **kw):
        return self.client.post("/api/code/start", json={"language": language, "code": code}, headers=HEADERS, **kw)

    def wait(self, run_id, until, limit=20):
        since, text, view = 0, "", {}
        deadline = time.time() + limit
        while time.time() < deadline:
            view = self.client.get(f"/api/code/poll/{run_id}?since={since}", headers=HEADERS).get_json()
            since = view["next"]
            text += "".join(t for _, t in view["chunks"])
            if until(view, text):
                return view, text
            time.sleep(0.1)
        self.fail(f"run did not reach the expected state; output so far: {text!r}, view: {view}")

    # --- safety ------------------------------------------------------------
    def test_needs_the_runner_header(self):
        response = self.client.post("/api/code/start", json={"language": "c", "code": "x"})
        self.assertEqual(response.status_code, 403)

    def test_refuses_other_computers(self):
        response = self.start(environ_base={"REMOTE_ADDR": "192.168.1.20"})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.get_json()["error"], content.CODE_FIELD["not_local"])

    def test_refuses_foreign_host_names(self):                 # DNS rebinding
        self.assertEqual(self.start(base_url="http://evil.example").status_code, 403)

    def test_can_be_switched_off(self):
        with patch.dict(os.environ, {"NOVA_LOCAL_RUNNER": "0"}):
            self.assertEqual(self.start().status_code, 403)

    def test_missing_compiler_explains_how_to_install(self):
        with patch("runner.availability", return_value={"java": False, "c": True}):
            response = self.start(language="java")
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.get_json()["error"], content.CODE_FIELD["not_installed"]["java"])

    def test_only_java_and_c(self):
        self.assertEqual(self.start(language="python").status_code, 400)

    # --- running -------------------------------------------------------------
    def test_interactive_input_like_a_terminal(self):
        with patch("runner.build_commands", program('name = input("Name? ")\nprint("Hi", name)')):
            run_id = self.start().get_json()["id"]
            self.wait(run_id, lambda v, text: "Name? " in text)
            sent = self.client.post(f"/api/code/input/{run_id}", json={"text": "Asha"}, headers=HEADERS)
            self.assertEqual(sent.status_code, 200)
            view, text = self.wait(run_id, lambda v, text: v["state"] == "done")
        self.assertIn("Hi Asha", text)
        self.assertEqual(view["exit_code"], 0)
        self.assertIsNone(view["ended"])

    def test_compile_errors_are_shown_and_nothing_runs(self):
        failing = 'import sys; sys.stderr.write("main.c:3:5: error: expected ;"); sys.exit(1)'
        with patch("runner.build_commands", program('print("should not run")', compile_source=failing)):
            run_id = self.start().get_json()["id"]
            view, text = self.wait(run_id, lambda v, text: v["state"] == "done")
        self.assertEqual(view["ended"], "compile")
        self.assertIn("expected ;", text)
        self.assertNotIn("should not run", text)

    def test_infinite_loop_is_stopped_by_the_cpu_limit(self):
        fast = copy.deepcopy(content.CODE_FIELD["languages"])
        for lang in fast:
            lang["seconds"] = 1
        with patch.dict(content.CODE_FIELD, {"languages": fast}), \
                patch("runner.build_commands", program("while True:\n    pass")):
            run_id = self.start().get_json()["id"]
            view, _ = self.wait(run_id, lambda v, text: v["state"] == "done", limit=15)
        self.assertEqual(view["ended"], "timeout")

    def test_waiting_for_input_does_not_use_up_the_time_limit(self):
        fast = copy.deepcopy(content.CODE_FIELD["languages"])
        for lang in fast:
            lang["seconds"] = 1
        with patch.dict(content.CODE_FIELD, {"languages": fast}), \
                patch("runner.build_commands", program('x = input("? ")\nprint("got", x)')):
            run_id = self.start().get_json()["id"]
            self.wait(run_id, lambda v, text: "? " in text)
            time.sleep(2.5)                                   # longer than the 1 s CPU limit
            self.client.post(f"/api/code/input/{run_id}", json={"text": "late"}, headers=HEADERS)
            view, text = self.wait(run_id, lambda v, text: v["state"] == "done")
        self.assertIsNone(view["ended"])
        self.assertIn("got late", text)

    def test_programs_never_see_novas_secret_keys(self):
        script = 'import os\nprint("key:", os.environ.get("GEMINI_API_KEY"))'
        with patch.dict(os.environ, {"GEMINI_API_KEY": "secret-for-test"}), \
                patch("runner.build_commands", program(script)):
            run_id = self.start().get_json()["id"]
            _, text = self.wait(run_id, lambda v, text: v["state"] == "done")
        self.assertIn("key: None", text)
        self.assertNotIn("secret-for-test", text)

    def test_stop_ends_a_waiting_program(self):
        with patch("runner.build_commands", program('input("? ")')):
            run_id = self.start().get_json()["id"]
            self.wait(run_id, lambda v, text: "? " in text)
            self.client.post(f"/api/code/stop/{run_id}", json={}, headers=HEADERS)
            view, _ = self.wait(run_id, lambda v, text: v["state"] == "done")
        self.assertEqual(view["ended"], "stopped")

    def test_page_knows_whether_java_and_c_can_run(self):
        html = self.client.get("/code").get_data(as_text=True)
        self.assertIn('"codeServer": {"local": true, "ready": {"c": true, "java": true}}', html)
        for lang in ("java", "c"):
            self.assertIn(f'data-lang="{lang}"', html)

    # --- helpers ---------------------------------------------------------------
    def test_java_class_detection(self):
        self.assertEqual(runner.java_class("public class Hello { }"), "Hello")
        self.assertEqual(runner.java_class("class A {}\nclass B { public static void main(String[] a) {} }"), "B")
        self.assertEqual(runner.java_class("int x;"), "Main")

    def test_build_commands_write_the_source(self):
        with tempfile.TemporaryDirectory() as folder, \
                patch("runner.find_tool", side_effect=lambda name: os.path.join(folder, name)):
            compile_cmd, run_cmd, _ = runner.build_commands("java", folder, "public class Hello {}")
            self.assertTrue(os.path.exists(os.path.join(folder, "Hello.java")))
            self.assertEqual(run_cmd[-1], "Hello")
            compile_cmd, run_cmd, _ = runner.build_commands("c", folder, "int main(void){return 0;}")
            self.assertTrue(os.path.exists(os.path.join(folder, "main.c")))
            self.assertIn("-include", compile_cmd)                 # unbuffered printf prompts


if __name__ == "__main__":
    unittest.main()
