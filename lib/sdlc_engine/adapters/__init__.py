"""Harness adapters normalize harness events into core.model.ToolCall values and encode Decisions for their harness.

The structural `HarnessAdapter` contract and temporary `AgentAdapter` alias live in
`sdlc_engine.core.contracts`. This package intentionally does not import them: guard hooks must not load `typing`.
Claude Code's adapter is `claude_code.py`.
"""
