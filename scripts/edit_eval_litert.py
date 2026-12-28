"""Arm L of the edit eval: arm B's one-shot flow, with the model run by LiteRT instead of Ollama.

Runs as a child of edit_eval.py, one trial per process. The LiteRT SDK class is imported only here, inside
main, so the selftest and tests still work where LiteRT isn't installed.
"""
import argparse
import asyncio
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def litert_config(cls, model_path, backend, cache_dir):
    """A stand-in for the OpenAI config class. It also drops `capabilities`: agent_config turns every tool
    off for a model with "gemma" in its name, which is an Ollama rule."""
    def make(**kwargs):
        for key in ("model", "base_url", "capabilities"):
            kwargs.pop(key, None)
        return cls(model_path=model_path, backend=backend, cache_dir=cache_dir, **kwargs)

    return make


def main():
    parser = argparse.ArgumentParser(description="LiteRT arm of the edit eval")
    for name in ("--workspace", "--model", "--base-url", "--task", "--litert-model", "--litert-cache"):
        parser.add_argument(name, required=True)
    parser.add_argument("--litert-backend", choices=("npu", "gpu", "cpu"), default="npu")
    args = parser.parse_args()

    from google.antigravity import LiteRTAgentConfig

    import code_agent
    from agl.app import agent_state
    from agl.platform import userdata

    make = litert_config(agent_state.with_state(LiteRTAgentConfig, userdata.data_dir), args.litert_model,
                         args.litert_backend, os.path.abspath(args.litert_cache))
    sdk = code_agent._sdk()._replace(LocalOpenAIAgentConfig=make)
    code_agent._sdk = lambda show=None: sdk
    asyncio.run(code_agent.run_one_shot(args.base_url, args.model, args.workspace, args.task))


if __name__ == "__main__":
    main()
