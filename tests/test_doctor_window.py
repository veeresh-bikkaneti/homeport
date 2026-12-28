"""doctor shows the loaded model's live window and what to attach to a bug report (#322)."""
import types
import unittest

from agl.app import doctor


def _run(ps):
    def get_json(url, **kwargs):
        if url.endswith("/api/ps"):
            if isinstance(ps, Exception):
                raise ps
            return ps
        return {"models": [{"name": "qwen3:8b"}]}

    ports = types.SimpleNamespace(
        sys=types.SimpleNamespace(version="3.12.3", prefix="/v", base_prefix="/x", platform="win32"),
        ollama=types.SimpleNamespace(check_service=lambda base, timeout=3: True),
        http=types.SimpleNamespace(get_json=get_json),
        config=types.SimpleNamespace(ollama_api_base=lambda: "http://127.0.0.1:11434"))
    lines = []
    doctor.run_doctor(ports=ports, out=lines.append)
    return "\n".join(lines)


class DoctorWindow(unittest.TestCase):
    def test_the_loaded_model_and_its_live_window_are_shown(self):
        text = _run({"models": [{"name": "qwen3:8b", "context_length": 16384}]})
        self.assertIn("Loaded now: qwen3:8b (window 16384 tokens)", text)

    def test_nothing_loaded_says_so(self):
        self.assertIn("Loaded now: nothing", _run({"models": []}))

    def test_a_failed_process_list_is_one_line_and_the_check_carries_on(self):
        text = _run(OSError("boom"))
        self.assertIn("Loaded now: not reported", text)
        self.assertIn("Next: python run.py", text)

    def test_it_says_where_the_log_is_for_a_bug_report(self):
        text = _run({"models": []})
        self.assertIn("System: win32", text)
        self.assertIn("Logs (attach to a bug report):", text)


if __name__ == "__main__":
    unittest.main()
