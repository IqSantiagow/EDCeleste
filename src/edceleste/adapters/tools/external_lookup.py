import functools
from collections.abc import Awaitable, Callable
from typing import Any

import httpx
from pydantic_ai import ToolReturn


def run_lookup_if_enabled_or_return_error(
    service_name: str,
) -> Callable[
    [Callable[..., Awaitable[dict[str, Any]]]],
    Callable[..., Awaitable[ToolReturn]],
]:
    """Decorator for a tool method that asks an outside service (EDSM,
    Spansh) and returns a dict. The object of the method must have a
    settings_service. The wrapped method keeps its name, parameters and
    docstring, so the LLM sees the same tool. It is written with
    -> dict[str, Any], but its callers always get a ToolReturn.
    When the external_apis switch is off, the wrapper returns an error
    ToolReturn without calling the method (so without any request). The
    switch is read on every call. Otherwise it awaits the method and wraps
    its dict in a ToolReturn with metadata is_error=False.
    A ValueError from the method (unknown system, unreadable answer; its text
    is passed on as it is) and any httpx.HTTPError (timeout, no network,
    error status) become an error ToolReturn with a sentence for the pilot
    that names service_name. Other exceptions are not caught and end the LLM
    turn."""

    def decorator(
        tool_method: Callable[..., Awaitable[dict[str, Any]]],
    ) -> Callable[..., Awaitable[ToolReturn]]:
        @functools.wraps(tool_method)
        async def wrapper(self: Any, *args: Any, **kwargs: Any) -> ToolReturn:
            if not self.settings_service.get_settings().external_apis.enabled:
                return _error_tool_return("Outside lookups are disabled by the user.")

            try:
                answer = await tool_method(self, *args, **kwargs)
            except httpx.TimeoutException:
                return _error_tool_return(f"{service_name} did not answer in time.")
            except httpx.HTTPStatusError as e:
                return _error_tool_return(
                    f"{service_name} answered with an error code: "
                    f"{e.response.status_code}."
                )
            except httpx.HTTPError:
                return _error_tool_return(f"{service_name} did not answer.")
            except ValueError as e:
                return _error_tool_return(str(e))

            return ToolReturn(return_value=answer, metadata={"is_error": False})

        return wrapper

    return decorator


def _error_tool_return(text: str) -> ToolReturn:
    """A ToolReturn with text as its return_value and metadata is_error=True,
    so COMMS shows an error and the LLM tells the pilot. Raises nothing."""
    return ToolReturn(return_value=text, metadata={"is_error": True})
