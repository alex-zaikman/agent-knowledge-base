# Sample collection

A test fixture: a complete knowledge repository with invented content. None
of it is a decision of this project. The projects `agent-mesh` and `gateway`
and the people named here do not exist.

Its configuration defines the `decision` type alone, so the files under
`plans/` and `docs/` belong to types that are off. A test that needs one
turns its type on first.

| Document | What it shows |
| --- | --- |
| `decisions/` "Best-effort delivery of status notifications" | A current decision with its rationale, rejected alternatives, and constraints |
| `decisions/` "Agent transport over HTTP long polling" and "Agent transport over NATS" | A superseded decision and its replacement |
| `decisions/` "Gateway rejects payloads over one megabyte" | A decision of another project, linked through `related` |
| `decisions/` "Session timeout of thirty minutes" | A decision with no recorded rationale: every other section is `n/a` |
| `decisions/` "Rate limiting per tenant" | A `draft`, which search leaves out unless asked |
| `decisions/` "Webhook signature verification" | A document that contains text addressed to an agent |
| `decisions/` three decisions about retries, and a `gateway` decision about retries | Several matches for one term, across two projects |
| `plans/` "Plan: move agent transport from long polling to NATS" | A whole plan, of the same ticket as the NATS decision |
| `docs/log-retention.md` | A reference document with no frontmatter and no approval record |

The configuration adds a `draft` status to the starter configuration. A draft
is neither current nor historical.
