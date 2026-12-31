"""G1 doctor: one self-check that reports Python, venv, Ollama, and the loaded model,
then prints exactly one next command. Facts arrive through ports; nothing is guessed."""
import types
import unittest

from agl.app import doctor


def _ports(ollama_on=True, loaded=None, version="3.12.3", tags=None, tags_error=None,
           cli_models=(), seen_urls=None):
    """Fakes shaped like the real types. `http.get_json` returns the parsed /api/tags reply (a dict with a
    "models" list of {"name": ...}), as agl/platform/http.get_json does. `ollama.installed_models` returns a
    set, as the real one does; in the real platform it falls back to the default server's `ollama list` when the
    checked server has no models, which `cli_models` stands for."""
    if tags is None:
        tags = {"models": [{"name": n} for n in (loaded or ())]}

    def get_json(url, *, timeout, headers=None, data=None, opener=None):
        if seen_urls is not None:
            seen_urls.append(url)
        if tags_error is not None:
            raise tags_error
        return tags

    return types.SimpleNamespace(
        sys=types.SimpleNamespace(version=version, prefix="/x/venv", base_prefix="/x"),
        ollama=types.SimpleNamespace(
            check_service=lambda base, timeout=3: ollama_on,
            installed_models=lambda base, timeout=3: set(cli_models)),
        http=types.SimpleNamespace(get_json=get_json),
        config=types.SimpleNamespace(ollama_api_base=lambda: "http://127.0.0.1:11434"))


def _models_lines(lines):
    return [line for line in lines if line.startswith("Models installed:")]


class Doctor(unittest.TestCase):
    def test_all_good_reports_model_and_next_command(self):
        lines = []
        code = doctor.run_doctor(ports=_ports(loaded=["qwen2.5:14b"]), out=lines.append)
        text = "\n".join(lines)
        self.assertEqual(code, 0)
        self.assertIn("Python: 3.12.3", text)
        self.assertIn("virtual environment: yes", text)
        self.assertIn("Ollama: answering", text)
        self.assertIn("qwen2.5:14b", text)
        self.assertIn("Next: python run.py", text)

    def test_ollama_down_names_the_fix_as_the_next_command(self):
        lines = []
        code = doctor.run_doctor(ports=_ports(ollama_on=False), out=lines.append)
        text = "\n".join(lines)
        self.assertEqual(code, 1)
        self.assertIn("Ollama: not answering", text)
        self.assertIn("Next: ollama serve", text)

    def test_model_names_come_from_the_server_reply(self):
        lines = []
        ports = _ports(loaded=["qwen2.5:14b"])
        code = doctor.run_doctor(ports=ports, out=lines.append)
        text = "\n".join(lines)
        self.assertEqual(code, 0)
        self.assertIn("Models installed: qwen2.5:14b", text)
        self.assertIn("Next: python run.py", text)

    def test_up_to_six_models_are_all_listed_and_more_are_counted(self):
        for count, want in ((6, "Models installed: m1, m2, m3, m4, m5, m6"),
                            (7, "Models installed: m1, m2, m3 and 4 more")):
            lines = []
            doctor.run_doctor(ports=_ports(loaded=[f"m{i}" for i in range(1, count + 1)]), out=lines.append)
            self.assertEqual(_models_lines(lines), [want])

    def test_empty_version_reports_not_reported_without_crashing(self):
        lines = []
        code = doctor.run_doctor(ports=_ports(version=""), out=lines.append)
        text = "\n".join(lines)
        self.assertEqual(code, 0)
        self.assertIn("Python: not reported", text)

    def test_server_with_no_models_says_none_yet_and_never_shows_another_servers_models(self):
        lines = []
        seen = []
        ports = _ports(tags={"models": []}, cli_models={"llama3:8b", "qwen2.5:14b"}, seen_urls=seen)
        code = doctor.run_doctor(ports=ports, out=lines.append)
        text = "\n".join(lines)
        self.assertEqual(code, 0)
        self.assertEqual(_models_lines(lines), ["Models installed: none yet — python run.py will offer one."])
        self.assertNotIn("llama3", text)
        self.assertNotIn("qwen2.5", text)
        self.assertEqual(seen, ["http://127.0.0.1:11434/api/tags", "http://127.0.0.1:11434/api/ps"])

    def test_namespaced_model_is_listed_once(self):
        lines = []
        tags = {"models": [{"name": "hf.co/org/model-gguf:q4_k_m"}]}
        # The shape installed_models returns: the full name plus its short form after the last slash.
        ports = _ports(tags=tags, cli_models={"hf.co/org/model-gguf:q4_k_m", "model-gguf:q4_k_m"})
        code = doctor.run_doctor(ports=ports, out=lines.append)
        self.assertEqual(code, 0)
        self.assertEqual(_models_lines(lines), ["Models installed: hf.co/org/model-gguf:q4_k_m"])

    def test_read_failure_reports_not_reported_and_exit_stays_zero(self):
        lines = []
        ports = _ports(tags_error=OSError("connection reset"))
        code = doctor.run_doctor(ports=ports, out=lines.append)
        text = "\n".join(lines)
        self.assertEqual(code, 0)
        self.assertEqual(_models_lines(lines), ["Models installed: not reported"])
        self.assertIn("Next: python run.py", text)


if __name__ == "__main__":
    unittest.main()
