# Request schema ownership

This Skill does not copy or rewrite the 3GPP OpenAPI schema.

The Host must inject the typed request class corresponding to the pinned
3GPP TS 29.502 Rel-19 OpenAPI component
`SmContextCreateData` (the JSON part of POST /sm-contexts). The
selection field `requestType` is an optional string enum; the Skill
selects only `INITIAL_REQUEST`.

The Runtime Next prototype also requires a separate Host-verified profile fact
(`requestedPduSessionType` and `requestedSscMode`) to preserve
the historical IPv4/SSC1 scope. These fields are not part of the
`SmContextCreateData` JSON component. They must come from a trusted
Host/Codec source, not from a local Skill schema or model-supplied data. Until
that source is bound, the precondition returns UNKNOWN and no mutation runs.

The test suite defines a small Host request fixture only. It is not a copied
or published 3GPP Schema and must not be used as a production request model.
