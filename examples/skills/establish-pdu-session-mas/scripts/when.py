"""Python selection rule for the Runtime Next prototype.

The event payload is Host-typed from the 3GPP SmContextCreateData component.
requestType is optional in the 3GPP schema, so absence never selects this Skill.
"""

from typing import Protocol


EVENT_TYPE = "nsmf.create-sm-context"
INITIAL_REQUEST = "INITIAL_REQUEST"


class CreateSmContextData(Protocol):
    requestType: str | None


class SelectionEvent(Protocol):
    type: str
    input: CreateSmContextData | None


def when(event: SelectionEvent) -> bool:
    request = getattr(event, "input", None)
    return (
        getattr(event, "type", None) == EVENT_TYPE
        and request is not None
        and getattr(request, "requestType", None) == INITIAL_REQUEST
    )
