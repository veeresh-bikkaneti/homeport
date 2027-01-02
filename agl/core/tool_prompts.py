"""Single source of truth for SDK file-tool schemas and prompt instructions (google-antigravity 0.1.23).

Arguments were dumped live from localharness.exe's /v1/chat/completions payload on SDK 0.1.23.
Every prompt that names a file tool builds its instruction text here so it cannot drift from the schema.
"""

import os

SDK_VERSION = "0.1.23"

# Tool name -> (required args, optional args), matching the JSON schema sent by localharness.exe.
FILE_TOOL_SCHEMAS = {
    "write_to_file": (
        ("TargetFile", "Overwrite", "CodeContent", "Description", "toolSummary", "toolAction"),
        ("Append", "ArtifactMetadata"),
    ),
    "view_file": (
        ("AbsolutePath", "toolSummary", "toolAction"),
        ("ContentOffset", "EndLine", "StartLine"),
    ),
    # Added 2026-12-26 from tests/data/tool_schemas_0_1_23.json (SDK 0.1.23); the wire name is replace_file_content.
    "replace_file_content": (
        ("TargetFile", "Instruction", "Description", "AllowMultiple", "TargetContent", "ReplacementContent",
         "StartLine", "EndLine", "toolSummary", "toolAction"),
        ("TargetLintErrorIds",),
    ),
}

_ARG_HINTS = {
    "TargetFile": "absolute path inside the workspace",
    "CodeContent": "the complete file contents, never empty unless the step asks for an empty file",
    "Overwrite": "`true` to replace or create",
    "Description": "short reason for the change",
    "AbsolutePath": "absolute path",
    "toolSummary": "2-5 word noun phrase",
    "toolAction": "2-5 word -ing phrase",
}


def all_args(tool_name):
    """All valid parameter names for `tool_name` (required + optional)."""
    required, optional = FILE_TOOL_SCHEMAS[tool_name]
    return required + optional


def required_args(tool_name):
    """Required parameter names for `tool_name`."""
    return FILE_TOOL_SCHEMAS[tool_name][0]


def _format_required(tool_name):
    parts = [f"`{name}` ({_ARG_HINTS[name]})" for name in required_args(tool_name)]
    if len(parts) > 1:
        return ", ".join(parts[:-1]) + ", and " + parts[-1]
    return parts[0]


def write_to_file_instruction():
    """One concise instruction naming every required argument of write_to_file."""
    return f"Call the `write_to_file` tool with ALL required parameters: {_format_required('write_to_file')}."


def view_file_instruction():
    """One concise instruction naming every required argument of view_file."""
    return f"To read an existing file first, call `view_file` with ALL required parameters: {_format_required('view_file')}."


def code_instructions():
    """Numbered file-tool instructions for code_agent.py prompts."""
    return (
        "Important Instructions:\n"
        f"1. To create or modify files, {write_to_file_instruction()}\n"
        f"2. {view_file_instruction()} Then write the whole updated file back with `write_to_file`.\n"
        "3. Keep explanations concise and always execute the file tool directly."
    )


def demo_instructions(target_demo):
    """Prompt for the first-run demo page in run.py."""
    return (
        f"Create an {os.path.basename(target_demo)} file with a modern dark-mode toggle at path {target_demo}. "
        "Keep all CSS and JavaScript inline (no external URLs or scripts). "
        f"{write_to_file_instruction()} Then stop. "
        "Do not suggest commands to open it."
    )


def step_instructions():
    """Short file-tool reminder appended to each /steps prompt."""
    return f"When creating or updating files, {write_to_file_instruction()}"
