"""Compatibility shim.

The guardrail implementations live in the top-level ``guardrails/`` package.
Existing code imports them as ``src.guardrails.*``; this package re-exports
them so both import paths work. Prefer moving the code into ``src/guardrails``
later and deleting this shim.
"""
