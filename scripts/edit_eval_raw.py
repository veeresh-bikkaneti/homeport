"""Arm A of the edit eval: the bare SDK, with its own default tools and policy.

No Homeport prompt text and no memory. Runs as a child of edit_eval.py, one trial per process.

  python scripts/edit_eval_raw.py --model M --base-url U --workspace DIR --state DIR --task-file FILE
"""
import argparse
import asyncio
import os
import sys
from pathlib import Path


async def run(args):
    from google.antigravity import Agent, LocalOpenAIAgentConfig
    state = Path(args.state)
    for name in ("app", "session"):
        os.makedirs(state / name, exist_ok=True)
    config = LocalOpenAIAgentConfig(model=args.model, base_url=args.base_url, workspaces=[args.workspace],
                                    app_data_dir=str(state / "app"), save_dir=str(state / "session"))
    task = Path(args.task_file).read_text(encoding="utf-8").strip()
    async with Agent(config) as agent:
        response = await agent.chat(f"{task}\nWorkspace: {os.path.abspath(args.workspace)}")
        sys.stdout.write(str(await response.text()) + "\n")


def main():
    parser = argparse.ArgumentParser(description="Raw SDK arm of the edit eval")
    for name in ("--model", "--base-url", "--workspace", "--state", "--task-file"):
        parser.add_argument(name, required=True)
    asyncio.run(run(parser.parse_args()))


if __name__ == "__main__":
    main()
