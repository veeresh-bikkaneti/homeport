"""The tool-call limit is visible: one plain line, then a fresh agent that answers."""

import asyncio
import unittest

from google.antigravity.types import StopReason

from agl.app import recover


class Reply:
    def __init__(self, text, reason):
        self.text, self.stop_reason = text, reason


class Scripted:
    """The first agent loops into the limit; every later one answers."""

    made = 0

    async def __aenter__(self):
        Scripted.made += 1
        self.number = Scripted.made
        return self

    async def __aexit__(self, *exc):
        return False

    async def chat(self, prompt):
        if self.number == 1:
            return Reply("", StopReason.MAX_TOOL_CALLS_EXCEEDED)
        return Reply("hello", StopReason.UNSPECIFIED)


async def turn(agent, message):
    return (await agent.chat(message)).text


class TestToolLimit(unittest.TestCase):
    def test_the_limit_is_said_and_the_next_message_gets_a_reply(self):
        Scripted.made, said = 0, []

        async def run():
            async with recover.LiveAgent(Scripted) as agent:
                first = await recover.send(agent, "loop", turn, environ={}, say=None, tell=said.append)
                second = await recover.send(agent, "hi", turn, environ={}, say=None, tell=said.append)
            return first, second

        self.assertEqual(asyncio.run(run()), ("", "hello"))
        self.assertEqual(len(said), 1)
        self.assertIn("limit of 200 tool calls", said[0])
        self.assertIn("starts a fresh chat", said[0])
