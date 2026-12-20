# Architecture & Runtime Decoupling

## 1. System Philosophy
This repository runs Google Antigravity autonomous coding agents on local, air-gapped workstations without external cloud dependencies, billing accounts, or mandatory Google Cloud API keys.

## 2. Core Invariants
- **Decoupled LLM Backend**: `google-antigravity` communicates with Ollama via `LocalOpenAIConnectionStrategy` at `http://localhost:11434/v1/chat/completions`.
- **Harness Communication**: Agents interact with workspace files through a local background binary harness. It talks over WebSockets using Protocol Buffers (`localharness_pb2`).
- **Open-Source Compatibility**: Compatible with custom builds of Google's Research AI Harness via `ANTIGRAVITY_HARNESS_PATH`.
- **Private by default**: chats, code and files stay on this PC, and there is no telemetry. The model menu looks up sizes, upgrades and search results online unless `--offline` (or `HOMEPORT_OFFLINE=1`) is on; setup downloads Python packages, Ollama and the model. Ollama is a separate program and may contact its own servers. Same wording as README "Private by default". Checked live Dec 20, 2026: with offline on, no outside connection from Homeport.

## 3. Session Topology
- **Antigravity IDE UI Session**: The upper chat panel in the Antigravity IDE runs on Google Cloud (Gemini Flash/Pro).
- **Local Agent Terminal Session**: The integrated terminal runs the local agent scripts (`run.py`, `code_agent.py`, `agent_with_workspace.py`) against Ollama.
- **Shared Memory Bridge**: Both environments read the same file-backed state (the local, untracked `CONTEXT_MEMORY.md` when it exists, `.wiki/`, `graphify-out/graph.json`, and `.memory/index.sqlite`).

