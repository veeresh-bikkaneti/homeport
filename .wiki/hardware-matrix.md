# Hardware Profile & Offloading Physics

## 1. Host Hardware Baseline
The example machine these pages were written on:
- **GPU**: NVIDIA RTX 5000 Ada Generation Laptop GPU (16,376 MiB / 16 GB dedicated GDDR6 VRAM).
- **CPU**: 13th Gen Intel Core i9-13950HX (24 cores / 32 threads).
- **RAM**: 128 GB DDR5 System Memory.
- **Driver / CUDA**: Driver 596.72 | CUDA 13.2.

## 2. Offloading Mechanics
- **Ollama Layer Splitting**: Ollama splits transformer layers across VRAM and system RAM when a model does not fit the card. `ollama ps` shows the split for a loaded model, and the model menu's fit word (`fits GPU`, `part on CPU`) reads it from `/api/ps` when the model is loaded.
  - `qwen2.5:14b` (9.0 GB) fits a 16 GB card at an 8K or 16K window. Native OpenAI tool calling.
  - `gemma2:27b` (15 GB) splits between GPU and CPU on a 16 GB card. Text and reasoning only; tool calling must be disabled.
- **CPU only**: Ollama honors `num_gpu: 0` per request. Measured Dec 20, 2026 on the machine above with a 3B model: about 15 tok/s on CPU against about 141 tok/s on GPU (one run each). Homeport has no switch for it yet (issue #274).
- LiteRT (`litert-lm`) is said to need 24 GB or more of VRAM for models over 16 GB. Not re-checked in this repo.

## 3. Hardware Tier Pick (`agl/core/ranking.py`, `hardware_tier_model`)
When no installed model can drive the agent, setup suggests one by VRAM and RAM:
- **`qwen2.5-coder:14b`**: VRAM 15 GB or more, or VRAM 8 GB or more with RAM 32 GB or more.
- **`qwen2.5-coder:7b`**: otherwise, VRAM 8 GB or more, or RAM 16 GB or more.
- **`llama3.2:3b`**: everything smaller, including CPU-only machines.
`agl/app/pick.py` prints the matching label (workstation, mid-tier, compact or CPU).
