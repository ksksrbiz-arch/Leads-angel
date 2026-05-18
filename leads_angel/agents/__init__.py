"""
Multi-agent subsystem for automated pipeline tasks.

Each agent is a self-contained Python class with a single ``run()`` method.
Agents are intentionally lightweight — they orchestrate existing modules
rather than duplicating logic.  An LLM integration layer can be dropped in
by overriding the ``_llm_complete()`` method on any agent.
"""
