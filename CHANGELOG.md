# Changelog

One version covers everything in this repository. Releases are Git tags
`vMAJOR.MINOR.PATCH` and follow semantic versioning: a major release drops a
supported configuration schema version or changes a documented behavior
incompatibly.

## 0.1.0

Supported configuration schema versions: 1.

- The `agent-knowledge-base` command: `init`, `search`, `list`, `show`,
  `approved-text`, `publish`, and `config`. It carries every rule that must
  hold exactly.
- `knowledge-publish` and `knowledge-search` skills in the Agent Skills
  format, verified on Claude Code. They call the command and keep only the
  judgment: whether a text is approved, what it is, and how to answer.
- The `.knowledge.yaml` connection file and configuration schema version 1.
- A `path` pattern per document type, so a team chooses its own file layout.
- `AKB_` environment variables for the connection, the cache directory, and
  search preferences. The team's rules are read only from the knowledge
  repository.
- Starter configuration, instructions, and templates, the setup guide, and
  the rules reference.
