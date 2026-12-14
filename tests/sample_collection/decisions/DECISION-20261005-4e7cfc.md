---
id: DECISION-20261005-4e7cfc
title: Gateway rejects payloads over one megabyte
status: active
project: gateway
repository: acme/gateway
source: https://github.com/acme/gateway/discussions/3
approved_by: omar-haddad
approved_at: 2026-10-05
approved_hash: 4e7cfcc6499ee13aba3427f01c8caafde5d86a57a0759fe34672cb87a401799e
created: 2026-10-05
tags: [limits]
supersedes: []
superseded_by: []
related: []
---
# Gateway rejects payloads over one megabyte

## Context

Gateway pods run with 256 MB of memory and buffer each request in full before
routing it.

## Decision

The gateway rejects any payload larger than one megabyte with status 413.

## Alternatives considered

- **Streaming large payloads.** Rejected. Routing needs the whole body to
  compute the tenant signature.
- **A limit of ten megabytes.** Rejected. Forty concurrent uploads of that
  size exhaust a pod's memory.

## Consequences

Larger content is uploaded to object storage and passed by reference.
