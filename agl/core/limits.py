"""Limits that more than one layer reads."""

# A model stuck calling tools would otherwise run for ever. Counted over the whole session.
MAX_TOOL_CALLS = 200
