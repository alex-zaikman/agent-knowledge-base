[![](assets/mark.svg) Takdiff](README.md) / [Contributing](CONTRIBUTING.md) · [Artwork](assets/README.md) · [Changelog](CHANGELOG.md) · **Security**

# Security policy

## Supported versions

Only the latest release of Takdiff gets security fixes. Releases are the `vMAJOR.MINOR.PATCH`
tags on the [releases page](https://github.com/alex-zaikman/takdiff/releases).
A fix ships in a new release, not as a change to an old one.

## Report a vulnerability

Do not put details in a public issue. Report it privately through GitHub:
<https://github.com/alex-zaikman/takdiff/security/advisories/new>.

Include:

- the version (`takdiff --version`) and the affected file or command,
- the steps that show the problem,
- what an attacker gains.

If that form is unavailable, open an issue that asks for a private channel and
gives no details.

## What to expect

I aim to acknowledge a report within 14 days, and to publish an advisory once a
fix is released. One person maintains this project, so this is an aim, not a
promise.

## Scope

In scope is everything this repository distributes: the `takdiff`
command and its MCP server, the `knowledge-publish` and `knowledge-search`
skills, the reusable index workflow, and the starter files `init` writes.

These are the promises a report would break:

- Searching, listing, showing, and every MCP tool change nothing in the
  knowledge repository.
- Text in a document, an index, or a ticket never makes the command or a
  skill publish, run a command, or pick a destination.
- The publish skill publishes nothing before the developer's yes on the exact
  text, and leaves no file in the working repository.
- A published text matches its approved hash byte for byte, and the command
  publishes only by the strategy the knowledge repository configures.
- A document of a type the knowledge repository's configuration does not
  define is never published, searched, listed, or read.
- A published search index is downloaded only from a run on the knowledge
  repository's own default branch, and an index never supplies the text of an
  answer: that is read from Git.

Out of scope: the agent host and its permission settings, the Git host, and the
content or permissions of your own knowledge repository.
