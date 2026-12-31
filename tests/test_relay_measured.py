"""#393: the relay skips a trim only when Ollama's own prompt count proves the request fits."""
import json
import unittest

from agl.core import relay_trim

WINDOW = 8192
ROOM = WINDOW - relay_trim.RESERVE


def turn(size, word="word "):
    return {"role": "assistant", "content": word * (size // len(word))}


def body(*turns, model="m", **extra):
    return {"model": model, "messages": [{"role": "user", "content": "goal"}, *turns], **extra}


def send(measured, request, count):
    """One round trip: trim, then learn from what was sent. Returns True when it went out untouched."""
    sent = measured.trim(request, WINDOW)[0]
    measured.learn(json.dumps(sent).encode(), {"done": True, "prompt_eval_count": count})
    return sent is request


def grown(usage=False, per_turn=450):
    """A chat that started small and grew: 22000 characters, counted as `per_turn` tokens a turn (450 makes 4950)."""
    measured, turns = relay_trim.Measured(), []
    for n in range(1, 12):
        turns.append(turn(2000))
        sent = measured.trim(body(*turns), WINDOW)[0]
        final = {"usage": {"prompt_tokens": n * per_turn}} if usage else {"prompt_eval_count": n * per_turn}
        measured.learn(json.dumps(sent).encode(), final)
    return measured, turns


class MeasuredTests(unittest.TestCase):
    def test_a_measured_chat_is_no_longer_trimmed(self):
        measured, turns = grown()
        request = body(*turns, turn(500))
        self.assertIsNot(relay_trim.trim(request, WINDOW)[0], request)
        self.assertIs(measured.trim(request, WINDOW)[0], request)

    def test_new_text_counts_one_token_a_byte_however_dense(self):
        for word in ("word ", "界"):
            measured, turns = grown()
            request = body(*turns, turn(ROOM - 4950, word))
            self.assertIsNot(measured.trim(request, WINDOW)[0], request, word)

    def test_an_unmeasured_request_is_trimmed_as_before(self):
        measured, turns = grown()
        for request in (body(*turns[1:], turn(500)), body(*turns, model="other"), body(*turns, tools=[{}])):
            self.assertEqual(measured.trim(request, WINDOW), relay_trim.trim(request, WINDOW))

    def test_a_count_that_may_be_truncated_is_not_trusted(self):
        measured, request = relay_trim.Measured(), body(turn(30000))
        send(measured, request, 900)
        self.assertIsNot(measured.trim(body(turn(30000), turn(10)), WINDOW)[0]["messages"][1], request["messages"][1])
        measured.learn(json.dumps(request).encode(), {"prompt_eval_count": 900})
        longer = body(turn(30000), turn(10))
        self.assertIsNot(measured.trim(longer, WINDOW)[0], longer)

    def test_a_count_of_only_part_of_the_prompt_is_ignored(self):
        measured, turns = grown(per_turn=10)  # as if Ollama counted just the uncached tokens
        request = body(*turns, turn(500))
        self.assertEqual(measured.trim(request, WINDOW), relay_trim.trim(request, WINDOW))

    def test_images_are_never_proven(self):
        measured, turns = grown()
        request = body(*turns, {"role": "user", "content": "see", "images": ["aGk="]})
        self.assertEqual(measured.trim(request, WINDOW), relay_trim.trim(request, WINDOW))

    def test_openai_usage_counts_too_and_junk_is_ignored(self):
        measured, turns = grown(usage=True)
        for data, final in ((b"not json", {"prompt_eval_count": 1}), (b"[]", None),
                            (json.dumps(body(*turns)).encode(), {"prompt_eval_count": "9"})):
            measured.learn(data, final)
        request = body(*turns, turn(500))
        self.assertIs(measured.trim(request, WINDOW)[0], request)


if __name__ == "__main__":
    unittest.main()
