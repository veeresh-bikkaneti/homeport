# Tool Execution & Safety Policies

## 1. Tool Call Schema
The Antigravity SDK routes tool calls via the OpenAI function-calling format to Ollama. The required arguments below are pinned in `agl/core/tool_prompts.py`, captured from `google-antigravity` 0.1.23 (PR 263):
- `write_to_file` (there is no `create_file` tool):
  - Required: `TargetFile`, `Overwrite`, `CodeContent`, `Description`, `toolSummary`, `toolAction`. Optional: `Append`, `ArtifactMetadata`.
  - Case-sensitivity matters. The argument names are written exactly as the harness schema has them.
- `view_file` reads a file. Required: `AbsolutePath`, `toolSummary`, `toolAction`.
- `replace_file_content` edits one in place.

## 2. Safety Policies
- **Ask first (default)**: `agl/app/agent_policy.py` builds `policy.confirm_run_command`. File tools work inside the workspace; every shell command shows the exact command and waits for `Run it? [y/N]`. No answer, Enter or a closed input means no.
- **Autonomous**: `AGL_AUTONOMOUS=1` (or `--autonomous` on `agent_with_workspace.py`) switches to `policy.allow_all()` and prints one warning.
- **Path Sanitization**: Relative paths resolve against `WORKSPACE_DIR` (default: `./workspace`). The harness blocks attempts to leave the workspace.

## 3. Model Compatibility Caveat
- `qwen2.5:14b` natively parses OpenAI function calls and executes tools.
- `gemma2:27b` in Ollama does NOT support tools schema (`registry.ollama.ai/library/gemma2:27b does not support tools`). For Gemma, tool execution must be disabled via `capabilities=CapabilitiesConfig(enabled_tools=[])`.
