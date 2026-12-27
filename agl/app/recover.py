"""Recover when the model sends a tool call Ollama can't parse (HTTP 500 "error parsing tool call").

The SDK never retries that 500, and the agent that got it is dead: later messages come back empty. So recovery
always opens a fresh agent. Sending the prompt again is off unless AGL_TOOLCALL_RECOVER=1.
"""
PARSE_ERROR = "error parsing tool call"
LIMIT = 2
NOTE = "An earlier attempt may have changed some files. Read the files before you edit them."


def notice(attempt, limit):
    return f"The model sent a tool call Ollama couldn't read. Trying again ({attempt} of {limit})."


class LiveAgent:
    """An agent that can be swapped for a fresh one, so whoever holds it never holds a dead one."""

    def __init__(self, new_agent):
        self._new_agent = new_agent
        self._context = None
        self._agent = None

    async def __aenter__(self):
        self._context = self._new_agent()
        self._agent = await self._context.__aenter__()
        return self

    async def __aexit__(self, *exc):
        return await self._context.__aexit__(*exc)

    async def renew(self):
        try:
            await self._context.__aexit__(None, None, None)
        except Exception:
            pass  # it is being thrown away because it already failed
        await self.__aenter__()

    async def chat(self, prompt):
        return await self._agent.chat(prompt)


async def send(agent, prompt, turn, *, environ, say):
    """Run `turn(agent, message)`, one full send and read. After the parse error the agent is renewed;
    with the switch on, the prompt is also sent again, at most LIMIT times."""
    message = prompt
    for attempt in range(1, LIMIT + 2):
        try:
            return await turn(agent, message)
        except Exception as exc:
            if not (hasattr(agent, "renew") and PARSE_ERROR in str(exc).lower()):
                raise
            await agent.renew()
            if environ.get("AGL_TOOLCALL_RECOVER") != "1" or attempt > LIMIT:
                raise
            say(attempt, LIMIT)
            message = f"{prompt}\n\n{NOTE}"
