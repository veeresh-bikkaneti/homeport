# LLMWiki: Master Knowledge Index & Registry

> **Format**: Karpathy-style canonical topic pages for token-optimized LLM and human comprehension.  
> **Rule**: When seeking conceptual knowledge, read the specific `.wiki/<topic>.md` file first before reading entire source trees.

---

## Topic Registry

| Topic File | Scope & Invariants | Token Size (characters ÷ 4) |
| :--- | :--- | :--- |
| [`architecture.md`](architecture.md) | Decoupled local runtime, OpenAI-compatible proxy, WebSocket harness. | ~415 tokens |
| [`hardware-matrix.md`](hardware-matrix.md) | VRAM/RAM offload, CPU-only speed, the hardware tier pick, RTX 5000 Ada profile. | ~431 tokens |
| [`model-hierarchy.md`](model-hierarchy.md) | Nanbeige, Qwen 2.5, DeepSeek scoring hierarchy, zero-download pre-flight logic. | ~697 tokens |
| [`tool-execution.md`](tool-execution.md) | Antigravity tool calling schema (`write_to_file`), the ask-first policy, workspace boundaries. | ~396 tokens |
| [`token-optimization.md`](token-optimization.md) | Why whole-repo prompts fail, what the token numbers do and don't show, retrieval rules. | ~281 tokens |
| [`memory-integrity.md`](memory-integrity.md) | Index invariants (stable vectors, per-doc backend, purge, closed connections). | ~233 tokens |
| [`consensus-governance.md`](consensus-governance.md) | Frozen Core invariants, Council deliberation pass rule, Advisor loop. | ~354 tokens |

---

## How Agents Navigate this Wiki
1. Run `python memory.py wiki <topic>` to read a topic into context.
2. In the `code_agent.py` interactive shell, type `/wiki <topic>` or `/memory <query>`.
3. To update or add topics, write Markdown in `.wiki/<topic>.md` and run `python memory.py index`.

