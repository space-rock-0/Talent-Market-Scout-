# ADR 0001: Orchestrator choice

- Status: accepted for the current prototype
- Context: the project ships three orchestrators (LangGraph, CrewAI, and
  custom), but the API currently constructs `AutonomousAgent` directly.
- Decision: no orchestrator is selected by default today. The default
  `POST /chat` path uses `AutonomousAgent`, which composes `Planner` and
  `Executor` directly. `LangGraphOrchestrator`, `CrewAIOrchestrator`, and
  `CustomOrchestrator` remain opt-in library components rather than runtime
  defaults. This reflects the code as shipped and avoids claiming framework
  behavior that the API does not invoke.
- Consequences: the default path is small and deterministic, with guardrails
  applied in one place, but it does not use graph state, CrewAI role
  coordination, or the custom plan/execute/critic loop. Selecting an
  orchestrator later requires an explicit factory or API configuration, plus
  integration tests for its state and error behavior. The existing
  orchestrator classes can still be tested independently, but their presence
  does not change `/chat` behavior.
