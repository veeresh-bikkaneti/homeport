# Security

Thanks for looking out for Homeport. Finding a hole helps everyone, so let's keep it quiet until a fix is out.

## Reporting a problem

Please don't open a public issue for a security problem. Use GitHub's private vulnerability reporting on `veeresh-bikkaneti/homeport`: open the Security tab and pick "Report a vulnerability". Only you and the maintainer can see it.

Tell us what you saw, how to make it happen, and what you think it could do. Rough notes are fine. We'll work through it with you from there.

## Supported versions

Only the latest release gets security fixes. If you're on an older one, update first and check whether the problem is still there.

## Threat model, in plain words

Homeport runs on your own PC for one person. Here is what it does and doesn't guard against.

- The relay and the page only listen on 127.0.0.1, which means this PC and nothing else.
- Web pages can't use them. In the December 12, 2026 audit, 35 hostile requests (18 against the relay, 17 against the page) carried foreign Host or Origin headers, and every one was refused.
- Any program running on this PC can read the page token. The page hands the token to anyone who asks on localhost. That's fine on a laptop that's yours alone. Don't run Homeport on a shared machine.
- The agent asks before it runs a shell command. It runs commands without asking only when you set `AGL_AUTONOMOUS=1` (or pass `--autonomous` to `agent_with_workspace.py`). Flip that switch when you're ready to hand over the wheel.
