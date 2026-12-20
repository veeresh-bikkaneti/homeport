# Token Optimization & Memory Fabric

## 1. Context Economics Problem
Reading a whole codebase into a local model's prompt fills its KV cache, delays the first token and pushes the window past its limit, so the model loses the start of the prompt. A local model runs a window of 8K to 64K tokens (Homeport runs the largest the GPU holds), far smaller than a full repo.

## 2. What the numbers say
- Graphify's own report cites a 31.1x to 128.8x token reduction against reading full files. Not re-measured in this repo (`docs/MEMORY_SPEC.md`).
- A wiki topic page is a few hundred tokens; see the sizes in `index.md`.
- No benchmark in this repo measures the memory engine's tokens per query yet.

## 3. Retrieval Strategy Rules
1. **Structural Code Questions** (e.g., "Where is function X called?"):
   Use `graphify query "<question>"` or `graphify path "<A>" "<B>"`.
2. **System Design & Invariants** (e.g., "What is the hardware profile?"):
   Use `python memory.py wiki <topic>`.
3. **Fuzzy Concepts, History, & Decisions** (e.g., "Why did we switch from LiteRT to Ollama?"):
   Use `python memory.py search "<query>"`.
