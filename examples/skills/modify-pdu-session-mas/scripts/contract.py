"""Contract design sketch for modify-pdu-session-mas.

This module intentionally does not export CONTRACT and is not importable as a
Runtime Skill yet. The source has a JSON Schema file and string Capability IDs;
the merged Runtime design requires a shared Python request type and canonical
Owner/Provider Capability objects. Neither binding is published by the pinned
source snapshot. Do not fabricate local Capability objects or duplicate the
request schema in a handwritten Python type.

Target shape once those dependencies exist:

    from ca_runtime import SkillContract
    from shared_request_types import ModifyRequest
    from mas_provider import SSM_PARSE_N1_MODIFY, UPN_MODIFY_QOS_DELTA
    from when import EVENT_TYPE

    CONTRACT = SkillContract(
        event_type=EVENT_TYPE,
        request_schema=ModifyRequest,
        capabilities=(SSM_PARSE_N1_MODIFY, UPN_MODIFY_QOS_DELTA),
    )

The import names above are placeholders, not published package paths.
The event type, request type and canonical Capability imports are unresolved.
The original JSON Schema is preserved under ../schemas/modify-request.schema.yaml.
"""
