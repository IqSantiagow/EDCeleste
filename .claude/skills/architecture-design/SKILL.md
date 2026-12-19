---
name: architecture-design
description: EDCeleste architecture — data flow from journal files to the LLM, what each layer under src/edceleste/ does, how to add a new game event, how the pydantic-ai LLMService and its tools work. Use when adding or changing services, projections, events, use cases, the DI container, LLM providers or tools, or when you need to know which layer a piece of code belongs in.
---

How a feature works is in the code and its docstrings, not here. This file holds only the rules you would break without knowing them, a line or two each. A new feature usually needs no edit here.

## Data flow

Game files → `GameWatcherService` → `EventBus` → projections → `GameStateService` → UI (through `use_cases/`) and `LLMService`

## Layers (`src/edceleste/`)

- `services/` — logic and IO; data models in `services/models/`
- `projection/` — turns game events into the game state and its sentences for the LLM
- `protocols/` — what use cases and the UI depend on instead of concrete services
- `use_cases/` — thin callables that turn service data into UI view models
- `adapters/tools/` — tools the LLM calls, and routines
- `containers/main_container.py` — all the wiring
- `ui/` — see the `ui-conventions` skill

## Rules

- **Startup loading:** an event with `is_startup_loading` only builds state. Anything new that reacts to a `GameEvent` (LLM request, sound, key press) must ignore it.
- **Projections** overwrite, never accumulate: loading the same files twice gives the same state. A new one goes into the ordered list in `GameStateService`.
- **Settings:** only the service that owns a config section reads it, and it registers itself with the event bus or hotkey service from its own `reload_service`. Those infrastructure services have no settings dependency, `reload_service` or `cold_start`.
- **Key presses:** a pilot command, from the LLM or Instinct, goes through `PerformGameAction`. Menu keys (`RoutineAction`) are pressed only by routines, which check the screen from Status.json before every key.
- **New LLM tool:** a method marked `@ToolRegister.register_tool` on a group given to `ToolRegister` in the container. Arguments and description come from its signature and docstring, never a hand-written JSON schema.
- **New game event:** model in `game_events.py`, then `JournalEventType` and the `JournalEvent` union in `journal_event.py`, then a projection (a test fails without one).
- **New side file:** a line in `SIDE_FILES`, a model with the `NonJournalFileEvent` marker, a projection.
