# Changelog

One version covers everything in this repository. Releases are Git tags
`vMAJOR.MINOR.PATCH` and follow semantic versioning: a major release drops a
supported configuration schema version or changes a documented behavior
incompatibly.

## 0.1.0

Supported configuration schema versions: 1.

- The `agent-knowledge-base` command: `init`, `search`, `show`,
  `approved-text`, and `publish`. It carries every rule that must hold
  exactly.
- `knowledge-publish` and `knowledge-search` skills in the Agent Skills
  format, verified on Claude Code. They call the command and keep only the
  judgment: whether a text is approved, what it is, and how to answer.
- The `.knowledge.yaml` connection file and configuration schema version 1.
- Starter configuration, instructions, and templates, a sample collection,
  the setup guide, and the rules reference.
