# Security

Thanks for looking out for Homeport. Finding a hole helps everyone, so let's keep it quiet until a fix is out.

## Reporting a problem

Please don't open a public issue for a security problem. Use GitHub's private vulnerability reporting on `veeresh-bikkaneti/homeport`: open the Security tab and pick "Report a vulnerability". Only you and the maintainer can see it.

Tell us what you saw, how to make it happen, and what you think it could do. Rough notes are fine. We'll work through it with you from there.

## Supported versions

Only the latest release gets security fixes. If you're on an older one, update first and check whether the problem is still there.

## Threat model, in plain words

Homeport runs on your own PC for one person. Here is what it does and doesn't guard against.

- Run on your PC, the relay and the page only listen on 127.0.0.1, which means this PC and nothing else. The Docker image listens on every address inside its container, so publish its port to 127.0.0.1 only, the way the example in the `Dockerfile` does.
- Other websites can't talk to them. A request that carries another site's Host or Origin header is refused.
- Any program running on this PC can read the page token. The page hands the token to anyone who asks on localhost. That's fine on a laptop that's yours alone. Don't run Homeport on a shared machine.
- The agent asks before it runs a shell command. It runs commands without asking only when you set `AGL_AUTONOMOUS=1` (or pass `--autonomous` to `agent_with_workspace.py`). Flip that switch when you're ready to hand over the wheel.
- The coding agent's shell commands run with your user rights and are not confined to the workspace. Only its file tools are.
- Shell commands are the only thing it asks about. It still reads and writes files and can fetch web pages without a question, because the SDK's ask-first setting gates `run_command` and allows the other tools (read from the installed SDK 0.1.23 source, Dec 12, 2026).
