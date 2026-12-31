"""Recover when the model sends a tool call Ollama can't parse (HTTP 500 "error parsing tool call").

The SDK never retries that 500, and the agent that got it is dead: later messages come back empty. So recovery
always opens a fresh agent. Whether the prompt is sent again is the caller's default
(on in normal chat, off in /steps); AGL_TOOLCALL_RECOVER=1 turns it on and =0 turns it off.
"""
# Ollama's 500, and the harness's "model output error: invalid tool call error (...)". Both leave a dead agent.
PARSE_ERRORS = ("error parsing tool call", "invalid tool call error")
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


async def send(agent, prompt, turn, *, environ, say, default_on=False):
    """Run `turn(agent, message)`, one full send and read. After the parse error the agent is renewed;
    with the switch on, the prompt is also sent again, at most LIMIT times."""
    message = prompt
    for attempt in range(1, LIMIT + 2):
        try:
            return await turn(agent, message)
        except Exception as exc:
            if not (hasattr(agent, "renew") and any(known in str(exc).lower() for known in PARSE_ERRORS)):
                raise
            try:
                await agent.renew()
            except Exception as renew_error:
                raise exc from renew_error  # the parse error is the real cause
            if not {"1": True, "0": False}.get(environ.get("AGL_TOOLCALL_RECOVER"), default_on) or attempt > LIMIT:
                raise
            say(attempt, LIMIT)
            message = f"{prompt}\n\n{NOTE}"
