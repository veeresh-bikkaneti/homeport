"""Recovery from a tool call Ollama can't parse. No real Ollama in here."""
import asyncio
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import edit_eval_trial  # noqa: E402

from agl.app import agent_code, recover, step_runner  # noqa: E402

PARSE = "error parsing tool call: invalid character 'W' looking for beginning of value (500)"
ON = {"AGL_TOOLCALL_RECOVER": "1"}


class Fleet:
    """Hands out fake agents. The first `fails` chats raise, and a failed agent stays dead, like the real one."""

    def __init__(self, fails, error=PARSE):
        self.fails, self.error, self.opened, self.prompts = fails, error, 0, []

    def __call__(self):
        fleet = self

        class Agent:
            dead = False

            async def __aenter__(self):
                fleet.opened += 1
                return self

            async def __aexit__(self, *exc):
                return False

            async def chat(self, prompt):
                fleet.prompts.append(prompt)
                dead, fails = self.dead, fleet.fails > 0

                async def stream():
                    if fails:  # raised while the reply is read, not only by chat()
                        fleet.fails -= 1
                        self.dead = True
                        raise RuntimeError(fleet.error)
                    if not dead:
                        yield "done"

                return stream()

        return Agent()


def talk(fleet, env, turns=1):
    said, replies = [], []

    async def turn(agent, message):
        return "".join([c async for c in await agent.chat(message)])

    async def main():
        async with recover.LiveAgent(fleet) as agent:
            for _ in range(turns):
                try:
                    replies.append(await recover.send(agent, "task", turn, environ=env,
                                                      say=lambda n, limit: said.append(recover.notice(n, limit))))
                except RuntimeError as exc:
                    replies.append(exc)

    asyncio.run(main())
    return replies, said


class Recover(unittest.TestCase):
    def test_one_bad_call_is_retried_on_a_fresh_agent(self):
        fleet = Fleet(1)
        replies, said = talk(fleet, ON)
        self.assertEqual(replies, ["done"])
        self.assertEqual(fleet.opened, 2)
        self.assertEqual(fleet.prompts, ["task", "task\n\n" + recover.NOTE])
        self.assertEqual(said, ["The model sent a tool call Ollama couldn't read. Trying again (1 of 2)."])

    def test_gives_up_after_two_and_leaves_a_live_agent(self):
        replies, said = talk(Fleet(3), ON, turns=2)
        self.assertEqual(str(replies[0]), PARSE)
        self.assertEqual(replies[1], "done")
        self.assertEqual(len(said), 2)

    def test_switch_off_changes_nothing(self):
        fleet = Fleet(1)
        replies, said = talk(fleet, {})
        self.assertEqual((str(replies[0]), fleet.opened, said), (PARSE, 1, []))

    def test_other_errors_are_not_retried(self):
        fleet = Fleet(1, error="500 out of memory")
        replies, said = talk(fleet, ON)
        self.assertEqual((str(replies[0]), fleet.opened, said), ("500 out of memory", 1, []))

    def test_execute_task_recovers(self):
        fleet, view = Fleet(1), mock.MagicMock()

        async def main():
            async with recover.LiveAgent(fleet) as agent:
                return await agent_code.execute_task(agent, "task", ".", with_memory=False, memory_search=None,
                                                     view=view)

        with mock.patch.dict("os.environ", ON):
            self.assertEqual(asyncio.run(main()), "done")
        self.assertIn("Trying again (1 of 2)", view.step_out.call_args[0][0])

    def test_step_mode_recovers(self):
        with mock.patch.dict("os.environ", ON):
            out = mock.MagicMock()
            self.assertEqual(asyncio.run(step_runner._ask(Fleet(1), "step", notes=out)), "done")
        self.assertIn("Trying again", out.write.call_args[0][0])


class Switches(unittest.TestCase):
    def config(self, env):
        sdk = mock.MagicMock()
        with mock.patch.dict("os.environ", env, clear=True):
            agent_code.agent_config(sdk, "http://x/v1", "m", ".")
        return sdk.LocalOpenAIAgentConfig.call_args[1]

    def test_sdk_retry_is_off_by_default(self):
        self.assertNotIn("retry_config", self.config({}))

    def test_sdk_retry_on(self):
        retry = self.config({"AGL_SDK_RETRY": "1"})["retry_config"]
        self.assertEqual(retry["api_retry"], {"max_retries": 2, "initial_sleep_duration_ms": 500})
        self.assertEqual(retry["model_output_retry"], {"max_retries": 2})

    def test_the_eval_child_gets_both_switches_and_nothing_else_of_ours(self):
        env = {"AGL_SDK_RETRY": "1", "AGL_TOOLCALL_RECOVER": "1", "AGL_OTHER": "1"}
        with mock.patch.dict("os.environ", env):
            child = edit_eval_trial._child_env(Path("trial"))
        self.assertEqual((child.get("AGL_SDK_RETRY"), child.get("AGL_TOOLCALL_RECOVER")), ("1", "1"))
        self.assertNotIn("AGL_OTHER", child)


if __name__ == "__main__":
    unittest.main()
