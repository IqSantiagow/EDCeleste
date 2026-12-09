from dataclasses import dataclass


@dataclass
class RoutineResult:
    """What a routine ended with. message is for the pilot and the LLM.
    ship_already_says_it is True when the ship says it out loud by itself, so
    the reply of the LLM is shown but not spoken."""

    message: str
    ship_already_says_it: bool = False
