"""#393: the relay learns each model's characters per token from Ollama's own prompt count."""
import json
import unittest

from agl.core import relay_trim

WINDOW = 8192
ROOM = WINDOW - relay_trim.RESERVE


def chars(body):
    return len(json.dumps(body, ensure_ascii=False))


def request(size, model="m", **extra):
    """A chat of about `size` characters with old turns that can be dropped."""
    messages = [{"role": "user", "content": "goal"}]
    for n in range(10):
        messages.append({"role": "assistant" if n % 2 else "user", "content": "word " * (size // 50), **extra})
    return {"model": model, "messages": messages + [{"role": "user", "content": "and now?"}]}


def reply(body, per_token):
    return {"done": True, "prompt_eval_count": int(chars(body) / per_token)}


def learned(per_token, model="m"):
    ratios = relay_trim.Ratios()
    body = request(8000, model)
    ratios.learn(json.dumps(body).encode(), reply(body, per_token))
    return ratios


class RatioTests(unittest.TestCase):
    def test_before_any_reply_the_safe_default_trims(self):
        body = request(24000)
        self.assertIsNot(relay_trim.Ratios().trim(body, WINDOW)[0], body)

    def test_measured_request_that_fits_is_no_longer_trimmed(self):
        body = request(24000)
        self.assertIs(learned(4.4).trim(body, WINDOW)[0], body)

    def test_over_the_window_is_still_trimmed_and_fits_at_the_real_ratio(self):
        new, _ = learned(4.4).trim(request(40000), WINDOW)
        self.assertLessEqual(chars(new) / 4.4, ROOM)

    def test_dense_text_makes_the_estimate_more_careful(self):
        body = request(12000)
        self.assertIs(relay_trim.Ratios().trim(body, WINDOW)[0], body)
        self.assertIsNot(learned(1.5).trim(body, WINDOW)[0], body)

    def test_ratio_has_a_ceiling(self):
        new, _ = learned(20).trim(request(40000), WINDOW)
        self.assertLessEqual(chars(new) / relay_trim.MOST_CHARS_PER_TOKEN, ROOM)

    def test_ratio_is_per_model(self):
        body = request(24000, "other")
        self.assertIsNot(learned(4.4).trim(body, WINDOW)[0], body)

    def test_openai_usage_counts_too(self):
        ratios, seen = relay_trim.Ratios(), request(8000)
        ratios.learn(json.dumps(seen).encode(), {"usage": {"prompt_tokens": int(chars(seen) / 4.4)}})
        body = request(24000)
        self.assertIs(ratios.trim(body, WINDOW)[0], body)

    def test_nothing_is_learned_from_tiny_prompts_images_or_junk(self):
        ratios, body = relay_trim.Ratios(), request(24000)
        for seen in (request(600), request(8000, images=["aGk="])):
            ratios.learn(json.dumps(seen).encode(), reply(seen, 4.4))
        for data, final in ((b"not json", {"prompt_eval_count": 900}), (b"[]", None),
                            (json.dumps(body).encode(), {"prompt_eval_count": "900"})):
            ratios.learn(data, final)
        self.assertIsNot(ratios.trim(body, WINDOW)[0], body)


if __name__ == "__main__":
    unittest.main()
