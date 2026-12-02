"""Selection entry for the MAS PDU Session Modify syntax experiment.

The source Skill defines Host-authenticated entryKind values but does not pin
the Host SelectionEvent.type. The value below is a proposal, not a source fact.
"""

from typing import Protocol


class SelectionEvent(Protocol):
    type: str
    input: object | None


# Proposed single event family: the three trusted entryKind variants converge
# on the same Skill. Confirm this name with the Host before executable use.
EVENT_TYPE = "pdu_session.modify"


def when(event: SelectionEvent) -> bool:
    return event.type == EVENT_TYPE and event.input is not None
