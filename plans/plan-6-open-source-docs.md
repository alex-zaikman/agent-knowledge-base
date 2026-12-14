# Plan: #6 — Open source documentation: README, contributing, security, and setup and usage guides

> **Changed by #1.** Milestone 1 shipped more than this plan assumed: the `agent-knowledge-base` command, a README with a "Get started" section, `docs/setup.md` with troubleshooting, `docs/reference.md`, and `CHANGELOG.md`. Part B extends those and does not write them again; `docs/usage.md` should link to the setup guide's publish, search, and "change or retire" sections. Installing needs the command as well as the skills. See [README.md](README.md#engine-first).

Cross-plan decisions are in [README.md](README.md). Read it first: it sets the build order, the names, the shared modules, and the `just` recipes this plan's checks run through.

## 1. Problem

This is documentation work, not a defect. The intended outcome: a visitor to the repository can tell what the project is, what works today, how to set it up and use it, how to contribute, how to report a vulnerability, and what conduct is expected.

Constraints:

- The repository is private, at design stage, with one maintainer and no product code. It is intended to become open source.
- A document must be accurate on the day it is written. Setup and usage documents cannot be accurate until milestone #1 ships the skills.
- A document that would be empty or would describe a process nobody runs is left out.
- The README's pitch is written in the owner's first-person voice and stays as it is.

Level and owner: files at the repository root, where GitHub looks for them, plus `docs/` for the two user guides. GitHub reads community health files from `.github/`, the root, or `docs/`, in that order ([GitHub: default community health files](https://docs.github.com/en/communities/setting-up-your-project-for-healthy-contributions/creating-a-default-community-health-file)). The root is chosen because a reader browsing the file list sees them without opening a folder. No wider comparison is needed: no code consumes these files.

State verified on `origin/main` at `3518775`: tracked files are `README.md`, `LICENSE`, `skills-lock.json`, `.agents/skills/**` (three skills and their MIT `LICENSE`), and three symlinks under `.claude/skills/`. There is no `AGENTS.md`, `.github/`, or `docs/`. `gh api repos/alex-zaikman/agent-knowledge-base/community/profile` reports `health_percentage: 42` with only `readme` and `license` set.

## 2. Goals and non-goals

Goals:

- **Part A (no dependency).** Revise `README.md`. Add `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, and `SECURITY.md`.
- **Part B (after #1 is closed as completed).** Add a "Get started" section to `README.md`. Add `docs/usage.md`. Extend the `docs/setup.md` that #1 ships where it leaves a gap. Update `CONTRIBUTING.md` and `SECURITY.md` to match what #1 shipped.
- The owner approves or declines each document before it is created. A declined document is skipped and no other document links to it.
- Each fact has one home. Other documents link to it.

Non-goals, with the trigger that would bring each back:

| Left out | Reason | Trigger |
| --- | --- | --- |
| `CHANGELOG.md` | No release exists. Keep a Changelog assumes versions. | The first release, owned by #1. Use the [Keep a Changelog 1.1.0](https://keepachangelog.com/en/1.1.0/) format and say that versions follow [Semantic Versioning](https://semver.org/), starting at `0.1.0`. |
| Issue forms, pull request template | A bug report cannot yet name a version or a host. `CONTRIBUTING.md` says what a report contains. | The first skill ships. |
| `AGENTS.md` | There are no build or test commands to give an agent. | The repository gains such commands. It points to `CONTRIBUTING.md`. |
| CLI, MCP, and index documentation | Their features do not exist. | #4 and #5 write and extend `docs/` themselves. |
| `NOTICE` | Apache 2.0 section 4 obliges redistributors to keep a `NOTICE` "if the Work includes" one. It does not oblige the licensor to create one ([licence text](https://www.apache.org/licenses/LICENSE-2.0)). The bundled development skills are MIT and already carry their licence at `.agents/skills/LICENSE`. | The project bundles an Apache-licensed dependency that has a `NOTICE`. |
| Per-file licence headers | The licence appendix describes them as the way to apply the licence to specific files. It does not require them. | The owner decides otherwise. |
| `SUPPORT.md` | The only channel is the issue tracker. One README line says so. | A second support channel. |
| `GOVERNANCE.md`, `MAINTAINERS.md`, `CODEOWNERS` | One maintainer. | A second maintainer. |
| `FUNDING.yml`, `CITATION.cff`, `ACCESSIBILITY.md`, roadmap file, website, badges, translations | No funding, not research software, no user interface. The milestone issues are the roadmap. | None foreseen. |

Also not done here: editing issues #1, #3, #4, #5; writing product code, skills, schema, or templates; making the repository public; changing repository settings.

## 3. Scenarios

Part A:

1. **Evaluator.** Given the revised README, when a person who has never seen the project reads it, then they learn what it does and why from the unchanged pitch, that nothing is installable yet, and where the milestones are.
2. **Contributor.** Given `CONTRIBUTING.md`, when a person wants to help, then they find it from the README, learn what is useful at design stage, that an issue comes before a pull request, the commit style, and that their contribution is licensed under Apache 2.0 with no CLA.
3. **Vulnerability reporter.** Given `SECURITY.md`, when a person finds a vulnerability, then they learn to report it privately and not in a public issue, what to include, and when to expect a reply.
4. **Conduct report.** Given `CODE_OF_CONDUCT.md`, when a participant wants to report behavior, then the document names a private contact that the owner supplied.
5. **Owner declines a document.** Given the approval question, when the owner answers no for one document, then it is not created, no other document links to it, and the final summary names it as declined. The issue's "Done when" counts a declined document as settled.
6. **No contact supplied.** Given the owner approves `CODE_OF_CONDUCT.md` but gives no contact, then the implementer asks once more for the contact. With still no contact, the document is not created with a placeholder. It is treated as declined and reported.
7. **Unchanged behavior.** The README's four pitch paragraphs, its "Further reading" list, `LICENSE`, `skills-lock.json`, `.agents/`, `.claude/`, and issues #1 to #5 are byte-for-byte unchanged.
8. **Nothing invented.** No Part A document names a command, file, or behavior that is absent from the repository.

Part B:

9. **#1 not completed.** Given #1 is still open, or closed as not planned, when the implementer reaches Part B, then it stops, writes nothing for Part B, and says so.
10. **First-time user.** Given #1 is closed, when a person follows only the README's "Get started" section in a fresh clone and a fresh Claude Code session, then they publish a plan and recall it.
11. **Other host.** Given a reader who uses Codex or Cursor, when they read the prerequisites, then they learn the skills are verified on Claude Code only.
12. **No `gh` and no GitHub integration.** Given such a reader, when they read about publishing, then they learn the skill pushes the branch and returns a compare link, and that no pull request is open.
13. **#1 built something different from its issue.** Given a file name or command that differs from issue #1's text, then the documents describe what is in the repository, and the summary lists the difference.
14. **#1 already documents a topic.** Given #1 ships its own setup example or reference, then the documents here link to it and do not restate it.

Both parts:

15. **Interrupted run.** Given some documents already exist from an earlier run, when the implementer starts again, then it checks them against this plan, asks approval only for the missing ones, and does not rewrite approved work.

## 4. Approach

### Approval before writing

Before creating or revising any file, the implementer asks the owner one short question that lists the documents of the current part, one line each, with a yes or no per line. For example, for Part A:

> May I write these? Answer yes or no for each.
> 1. `README.md` (revise): say what works today and link the documents below.
> 2. `CONTRIBUTING.md`: how to contribute.
> 3. `CODE_OF_CONDUCT.md`: expected conduct. Needs a private contact address from you.
> 4. `SECURITY.md`: how to report a vulnerability.

The question does not describe sections or wording. The owner reviews the content in the pull request. Links between documents are written only after the answers are known, so a declined document is never linked. If the owner declines the README revision, the other approved documents are still written; GitHub surfaces them by file name, and the summary says the README does not link them.

### Part A documents

**`README.md` (revise).** The file keeps its voice: first person, plain sentences.

- Keep the four pitch paragraphs and "Further reading" unchanged.
- Rewrite the **Status** line. It now says "Design draft. The pilot will measure…", and the pilot (#2) is closed as not planned. The new line says the project is at design stage, that nothing is installable yet, and that the first milestone builds the two skills on Git and text search. It keeps the link to the milestones.
- Add a short **Contributing** section after "Further reading": questions and feedback go to the issue tracker, with links to each approved document among `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, and `SECURITY.md`.
- Remove the **Development skills** section. Its setup detail moves to `CONTRIBUTING.md`. If `CONTRIBUTING.md` is declined, the section stays. The **License** section gains one sentence: the installed skills under `.agents/skills` keep their MIT licence, with the existing link.

A README answers what the project does, why it is useful, how to get started, and where to get help, and says so when the project is not ready for use ([opensource.guide](https://opensource.guide/starting-a-project/)).

**`CONTRIBUTING.md`.** OpenSSF's passing criteria require that the project explain how to give feedback and the contribution process, and suggest stating the requirements for an acceptable contribution ([`interact`, `contribution`, `contribution_requirements`, `report_process`](https://www.bestpractices.dev/en/criteria/0)). Sections:

1. Where the project stands: design stage, one maintainer, replies are best effort.
2. What helps now: comments on the milestone issues, and corrections to the documents.
3. Reporting a problem or proposing a change: open an issue. Say what you did, what you expected, and what happened. Vulnerabilities go through `SECURITY.md`.
4. Pull requests: open an issue first for anything larger than a small fix. Branch from `main`. One concern per pull request. Open it as a draft. Commit subjects follow the style in the history: a type, a colon, and a summary, as in `docs: …` and `chore: …`. The maintainer reviews and merges.
5. Development skills: the content moved from the README. The skills are committed, so a clone has them. `skills-lock.json` pins them. `npx skills install` restores them from the lock, and `npx skills update` moves them forward after asking whether to update project or global skills ([vercel-labs/skills README](https://github.com/vercel-labs/skills#restore-project-skills), [command reference](https://github.com/vercel-labs/skills/blob/main/docs/commands.md)). The implementer confirms the exact flags with `npx skills update --help` before writing them. `code-conventions` and `test-conventions` are the rules for code and tests. `plan-issue` is how an issue becomes a plan.
6. Licence: contributions are accepted under Apache 2.0, as section 5 of the licence states. There is no CLA and no sign-off. Files need no licence header. Third-party material keeps its own licence.
7. Conduct: a link to `CODE_OF_CONDUCT.md`, if approved.

It names no build or test command, because none exists.

**`CODE_OF_CONDUCT.md`.** The Contributor Covenant 3.0, taken unchanged from <https://www.contributor-covenant.org/version/3/0/code_of_conduct/code_of_conduct.md>. Two edits only: replace `[NOTE: describe your means of reporting here.]` with the owner's contact, and remove the bracketed `[NOTE: The remedies and repairs…]` line, keeping the suggested remedies. Keep the Attribution section, which the CC BY-SA 4.0 licence of the text requires.

**`SECURITY.md`.** GitHub asks a security policy to state the supported versions and how to report a vulnerability ([GitHub: adding a security policy](https://docs.github.com/en/code-security/getting-started/adding-a-security-policy-to-your-repository)). OpenSSF requires a published reporting process and, where private reports are supported, how to send them ([`vulnerability_report_process`, `vulnerability_report_private`](https://www.bestpractices.dev/en/criteria/0)). Sections:

1. Supported versions: no release exists yet. Once releases exist, the latest release gets security fixes.
2. Reporting: do not put details in a public issue. Use GitHub's private vulnerability reporting at `https://github.com/alex-zaikman/agent-knowledge-base/security/advisories/new`. Say what to include: the affected file, the steps, and the impact. Fallback, in case the report form is unavailable: open an issue that asks for a private channel and gives no details.
3. What to expect: the maintainer aims to acknowledge a report within 14 days, the limit OpenSSF sets in `vulnerability_report_response`, and discloses after a fix. It is worded as an aim, because one person maintains the project.
4. Scope: everything this repository distributes. Part A does not list skills, a schema, or a package, because none exists yet; Part B names what #1 shipped. Out of scope: the agent host, the Git host, and the content or permissions of a customer's own knowledge repository.

GitHub offers private vulnerability reporting to "owners and administrators of public repositories" ([GitHub: configuring private vulnerability reporting](https://docs.github.com/en/code-security/security-advisories/working-with-repository-security-advisories/configuring-private-vulnerability-reporting-for-a-repository)). While the repository is private, no outside reporter can see it, so the link is not yet needed. Enabling the setting is an item in the issue's "When the repository goes public" checklist. The fallback sentence keeps a private path open if that step is missed.

### Part B documents

Part B starts only when #1 is closed as completed. The implementer first reads what #1 shipped: the two skills, the setup example, the starter templates, the schema, and any documents. Those are the source of truth.

- **`README.md` "Get started"**, placed after Status. The shortest path, using the coding repository as its own knowledge repository (`repository: .`): prerequisites, install the skills, add the connection file, publish a plan, search for it. It replaces the "nothing is installable yet" statement in Status. It links to `docs/setup.md` and `docs/usage.md` for everything else.
- **`docs/setup.md` (extend).** #1's plan ships this file with prerequisites, install and pin, connecting a repository, invocation, and upgrade, and creates `CHANGELOG.md`. Add in place only what it lacks from this list: a new or an existing repository; a separate knowledge repository or the coding repository itself; credentials for local, sandboxed, and cloud agents; what to do when a step fails. Create the file only if #1 shipped none.
- **`docs/usage.md`.** Publishing an approved plan. Searching for a decision. Fitting both into an existing workflow. Where each kind of customization belongs.
- **`CONTRIBUTING.md` and `SECURITY.md` (update).** Add how to run the tests #1 shipped, and name the supported version if #1 made a release.

Rules:

- Link to #1's setup example, templates, and schema. Do not copy their content. If #1 already ships a document that covers a topic above, link to it and leave that topic out here.
- State #1's limits: verified on Claude Code only, and a pull request needs the `gh` CLI or the agent host's GitHub integration. Their one home is the prerequisites in `docs/setup.md`. The README's "Get started" gives each in one clause and links there, so milestone #5 has one place to update when it verifies more hosts.
- Run every command as written before it goes in a document.
- Describe what is in the repository, not what issue #1 says.

### Delivery

One pull request per part, on a branch from `main`, opened as a draft. Commit subjects use the `docs:` prefix.

## 5. Alternatives considered

- **Do nothing until the code exists.** Lost because the contribution, conduct, and security documents do not depend on code, and the README's status line is already wrong.
- **The full community set now**, adding issue forms, a pull request template, `SUPPORT.md`, `CHANGELOG.md`, and `GOVERNANCE.md`. This would raise GitHub's community profile score. Lost because each of those would be empty or describe a process nobody runs. Among comparable projects, `github/spec-kit` ships contributing, conduct, security, support, changelog, and templates. `Fission-AI/OpenSpec` ships contributing, security, changelog, maintainers, and templates. `obra/superpowers` ships a code of conduct, release notes, and templates. `tobi/qmd` ships a changelog and no community files. `anthropics/skills` ships a README and third-party notices. The first three also ship `AGENTS.md`, which this plan defers until there are commands to put in it.
- **Write setup and usage now from issue #1's text.** Lost because #1's plan may change file names and commands, and a wrong setup guide is worse than none.
- **Split Part B into its own issue.** A fair alternative. Kept together because the request is one issue covering setup, use, and contribution. The parts ship as separate pull requests.
- **Contributor Covenant 2.1**, which GitHub's template picker offers. Lost to 3.0 because 3.0 is the current version and is shorter. GitHub's community profile detects the file by name either way.
- **A contact e-mail address in `SECURITY.md`.** Lost to GitHub's private reporting, which keeps the report, the fix, and the advisory in one place and publishes no address.
- **Put the documents in `.github/`.** Lost because the root is where a reader looks first.

## 6. Compatibility

No public symbol, configuration field, default, or wire shape changes. The README keeps its file name and its pitch. The "Development skills" heading and its anchor disappear from the README; nothing in the repository links to that anchor. No versioning impact.

## 7. Cross-cutting

- **Security.** `SECURITY.md` publishes no address. `CODE_OF_CONDUCT.md` publishes the one contact the owner chooses. No document contains a credential or a private path.
- **Running cost.** None. Part B adds one script and one recipe. No CI job or dependency is added.
- **Platforms.** The documents are plain Markdown that GitHub renders. Commands in Part B are run on the implementer's platform; a command known to differ on Windows is marked.
- Logging, concurrency, and ordering: n/a.

## 8. Test plan

Documents have no automated tests in this repository. Each scenario has a check.

| Scenario | Check |
| --- | --- |
| 1, 7 | After the commit, `git diff origin/main...HEAD -- README.md` shows the pitch paragraphs and "Further reading" untouched. `git diff --stat origin/main...HEAD` lists only the planned files. |
| 2, 3, 4 | Read each document as its reader and confirm each item in section 4's outline is present. |
| 5, 6 | Search the documents for links to a declined file; expect none. The final summary names each declined document. |
| 8 | For every command and path a Part A document names, confirm it exists: `npx skills --help` lists `install` and `update`; each path passes `test -e`. |
| Links | The two link commands in section 10, with their two stated exceptions. |
| 9 | `gh issue view 1 --json state,stateReason -q '.state + " " + .stateReason'` prints `CLOSED COMPLETED` before any Part B file is written. |
| 10 | A cold read: a fresh clone and a fresh Claude Code session, with only the README's "Get started" section as instructions, ends with a published plan and a search that recalls it. A fresh agent session may act as the reader. |
| 11, 12 | Search Part B documents for the Claude Code statement and the `gh` statement. |
| 13, 14 | Every path and command in Part B exists in the repository. No block of #1's setup example, templates, or schema is copied. |
| 15 | `git status` and `ls` before writing; existing planned files are compared with section 4 and not recreated. |

## 9. Design validation

All rows are design walkthroughs. No document exists yet, so nothing was executed against the result. The executed checks are those under "Evidence gathered" below.

| # | Expected outcome | Design trace | Verdict | Check still needed |
| --- | --- | --- | --- | --- |
| 1 | Reader learns what, why, status, milestones | Pitch unchanged; Status rewritten; milestones link kept | Supported | Diff review |
| 2 | Reader can contribute without asking how | `CONTRIBUTING.md` sections 1 to 6; README links it | Supported | Outline check |
| 3 | Private report path, contents, reply time | `SECURITY.md` sections 2 and 3. If the setting is not enabled at go-public, the fallback sentence still gives a path without public details | Supported. While private, the report link is inert and no outside reader exists | Enable the setting at go-public; issue checklist carries it |
| 4 | A real private contact | Owner supplies it with the approval answer | Supported | Contact present, no placeholder text |
| 5 | Declined document absent and unlinked | Approval precedes writing; links written after answers; README keeps "Development skills" if `CONTRIBUTING.md` is declined | Supported | Link search |
| 6 | No placeholder contact | One more ask, then treated as declined | Supported | `grep -n 'NOTE:' CODE_OF_CONDUCT.md` prints nothing |
| 7 | Other files unchanged | Only planned files are edited | Supported | `git diff --stat` |
| 8 | Nothing invented in Part A | Outlines name only existing files and the verified `skills` commands | Supported | Path and command check |
| 9 | Part B waits for #1 | State and state-reason check is Part B's first step | Supported | `gh issue view 1` |
| 10 | First-time user succeeds | "Get started" is written from commands that were run, then cold-read | Unconfirmed until #1 exists; non-blocking for Part A | Cold read |
| 11, 12 | Limits stated | Part B rule | Supported | Text search |
| 13 | Docs match the repository | Rule: describe what is built; summary lists differences | Supported | Path and command check |
| 14 | No duplicate of #1's documents | Rule: link, do not restate | Supported | Review against #1's files |
| 15 | Rerun is safe | First step compares existing files with the plan | Supported | `git status` |

Failure and recovery: the work is file edits on a branch. An interrupted run leaves a partial branch that scenario 15 covers. Concurrency and retries: n/a beyond that.

Evidence gathered (executed, read-only):

- `gh api repos/alex-zaikman/agent-knowledge-base/community/profile` works on the private repository and reports `readme` and `license` only.
- `curl -sIL https://www.contributor-covenant.org/version/3/0/code_of_conduct/code_of_conduct.md` returns 200 as `text/markdown`. The text has exactly two `[NOTE: …]` markers.
- The vercel-labs/skills README documents `npx skills install` as "Restore skills from the lock" and `npx skills update`.
- `git log` subjects on `origin/main` all use `docs:` or `chore:`.
- Both link commands in section 10 were run under zsh on a scratch copy of the Contributor Covenant 3.0 text and a test file. They reported a planted broken relative link, extracted every URL cleanly, and printed `200` for each real one.

Limitations:

- The community profile's handling of a Contributor Covenant 3.0 file is not confirmed by a run. The profile reports `code_of_conduct_file` for any file of that name, which is what the check uses.
- The report link and the private-reporting setting can only be exercised once the repository is public.
- Part B's content depends on what #1 ships and is validated only when written.

Risks accepted:

- **Process a solo maintainer does not keep.** The reply time is an aim, the contribution process is four short rules, and the owner approves the code of conduct and its contact before it is written.
- **Part B drifts as #4 and #5 change commands and hosts.** The documents link to #1's files and keep each limit in one place. Milestones #4 and #5 own the documentation of what they add.

## 10. Definition of done

Part A may run before the `justfile` exists, so its link checks, 3 and 4, are run by hand as written. Part B moves those two pipelines into `scripts/check-docs.sh` and adds the recipe `just docs-check`, a one-line call to that script, which `just ci` then runs.

The repository has no validation instructions of its own, so the checks are these. Run them from the repository root.

Part A:

1. After the commit, `git fetch origin && git diff --stat origin/main...HEAD` lists only `README.md`, `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, and `SECURITY.md`, less any the owner declined.
2. `git diff origin/main...HEAD -- README.md` shows no change inside the four pitch paragraphs or "Further reading".
3. Relative links resolve. This prints nothing. It works in zsh and bash, with or without a `docs/` directory:

   ```sh
   find . -maxdepth 2 -name '*.md' -not -path './.agents/*' -not -path './.claude/*' | while read -r f; do
     grep -oE '\]\([^)]+\)' "$f" | sed -E 's/^\]\(//; s/\)$//; s/#.*$//' \
       | grep -vE '^(https?:|mailto:)' | sort -u \
       | while read -r p; do [ -z "$p" ] || [ -e "$(dirname "$f")/$p" ] || echo "BROKEN $f -> $p"; done
   done
   ```

4. External links load. Each line of this prints `200`, with the two exceptions below:

   ```sh
   find . -maxdepth 2 -name '*.md' -not -path './.agents/*' -not -path './.claude/*' \
       -exec grep -ohE 'https?://[^])> "`<]+' {} + | sed -E 's/[.,;:]+$//' | sort -u \
     | while read -r u; do printf '%s %s\n' "$(curl -sL -o /dev/null -w '%{http_code}' --max-time 20 -A 'Mozilla/5.0' "$u")" "$u"; done
   ```

   Exceptions while the repository is private, where `curl` prints `404`: the link to this repository's issues, confirmed by `gh issue list --repo alex-zaikman/agent-knowledge-base` succeeding; and the `security/advisories/new` link, which can only be opened once the repository is public and is covered by the issue's go-public checklist.

5. `grep -n 'NOTE:' CODE_OF_CONDUCT.md` prints nothing.
6. After the pull request merges, `gh api repos/alex-zaikman/agent-knowledge-base/community/profile -q '.files | to_entries | map(select(.value != null) | .key)'` includes `readme`, `license`, `contributing`, and `code_of_conduct_file`, less any the owner declined.
7. The final summary lists each document as written or declined.

Part B:

8. `gh issue view 1 --json state,stateReason -q '.state + " " + .stateReason'` prints `CLOSED COMPLETED`. A milestone closed as not planned does not open Part B.
9. The cold read in the test plan ends with a published plan and a search that recalls it. The summary includes its transcript or a link to it.
10. `just docs-check` passes with the `docs/` files present.
11. Each command in the Part B documents appears in the summary with the output of running it.

Pull request rules: the repository states none. Open each pull request as a draft and mark it ready after the owner has read it. Approval of this plan is not proof that the documents are written or correct.

The two "When the repository goes public" items in the issue stay open until the owner makes the repository public. They are not part of either pull request.

## Implementation Prompt

You are implementing issue #6, "Open source documentation: README, contributing, security, and setup and usage guides", in `alex-zaikman/agent-knowledge-base`. The plan above this prompt is the agreed design. Read the issue and the whole plan before you start.

**What this is.** Documentation work, not a defect. The outcome: a visitor can tell what the project is, what works today, how to set it up and use it, how to contribute, how to report a vulnerability, and what conduct is expected. The level is plain Markdown files at the repository root, plus `docs/` for two user guides. Do not solve this by adding tooling, templates, or a website.

**Step 1. Review the plan against the repository as it is now.** Run `git fetch origin` and read `origin/main`. Earlier milestones may have landed and may differ from this plan. Compare what exists with sections 3 and 4: files already present, the README's current text, any `AGENTS.md`, `docs/`, or `.github/`, and whether #1 has shipped. Adjust the plan where the repository differs, say what you changed and why, and only then continue. If planned documents already exist from an earlier run, check them against section 4 and do not rewrite them.

**Step 2. Decide which part you can do.** Part A has no dependency. Part B needs `gh issue view 1 --json state,stateReason -q '.state + " " + .stateReason'` to print `CLOSED COMPLETED`. If it does not, do Part A only, write nothing for Part B, and say so in your summary.

**Step 3. Get the owner's approval before creating or revising any document.** Ask one short question that lists the documents of the part you are about to write. Give each document one line: its name and its purpose. Ask for a yes or no per document. Do not describe sections, wording, or details, and do not walk the owner through the content; they will read it in the pull request. For Part A:

> May I write these? Answer yes or no for each.
> 1. `README.md` (revise): say what works today and link the documents below.
> 2. `CONTRIBUTING.md`: how to contribute.
> 3. `CODE_OF_CONDUCT.md`: expected conduct. Needs a private contact address from you.
> 4. `SECURITY.md`: how to report a vulnerability.

For Part B, ask the same way about the README "Get started" section, the additions to the `docs/setup.md` that #1 shipped, `docs/usage.md`, and the updates to `CONTRIBUTING.md` and `SECURITY.md`.

Skip every document the owner declines. Do not link to a declined document from any other document. If the code of conduct is approved without a contact, ask once more for the contact; with still none, skip it. Never write a placeholder contact. Wait for the answer before writing anything.

**Step 4. Write the approved documents** as section 4 of the plan describes them. Rules that are not negotiable:

- Keep the README's four pitch paragraphs and "Further reading" unchanged, and keep its first-person voice in what you add.
- A document names only commands, files, and behavior that exist in the repository on the day you write it. Run every command before you write it down.
- One home for each fact. Other documents link to it. In Part B, link to the setup example, templates, and schema that #1 shipped; do not copy them. If #1 already ships a document on a topic, link to it and leave that topic out.
- In Part B, describe what is in the repository, not what issue #1 says. State that the skills are verified on Claude Code only, and that opening a pull request needs the `gh` CLI or the agent host's GitHub integration; without either, the skill pushes the branch and returns a compare link. The home for both statements is the prerequisites in `docs/setup.md`.
- Take the Contributor Covenant 3.0 text unchanged from <https://www.contributor-covenant.org/version/3/0/code_of_conduct/code_of_conduct.md>, with only the two edits section 4 names. Keep its Attribution section.
- Use short plain sentences.

**Non-goals.** Do not create `CHANGELOG.md`, issue forms, a pull request template, `AGENTS.md`, `NOTICE`, licence headers, `SUPPORT.md`, `GOVERNANCE.md`, `MAINTAINERS.md`, `CODEOWNERS`, `FUNDING.yml`, `CITATION.cff`, `ACCESSIBILITY.md`, a roadmap file, a website, badges, or translations. Do not edit issues #1, #3, #4, or #5. Do not write product code, skills, a schema, or templates. Do not add a CI job, and add no tooling beyond the `docs-check` script and recipe in Part B. Do not make the repository public or change its settings. No library is adopted.

**Files.** Part A: `README.md`, `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `SECURITY.md`. Part B: `README.md`, `docs/setup.md`, `docs/usage.md`, `CONTRIBUTING.md`, `SECURITY.md`, `scripts/check-docs.sh`, and the `docs-check` recipe in the `justfile`. There is no test code. The checks are those in sections 8 and 10.

**Validated scenarios.** Scenarios 1 to 15 in section 3 passed a design walkthrough (section 9). Nothing was executed against real documents. Remaining checks and limits:

- Scenario 10, the first-time user, is unconfirmed until #1 exists. Prove it with the cold read: a fresh clone and a fresh Claude Code session, following only the README's "Get started" section, ends with a published plan and a search that recalls it.
- The `security/advisories/new` link and private vulnerability reporting can only be exercised once the repository is public. Leave the issue's two "When the repository goes public" items open and name them in your summary.
- Confirm the `npx skills` commands and flags with `npx skills --help` before you write them in `CONTRIBUTING.md`.

**Delivery.** One pull request per part, on a branch from `main`, opened as a draft. Commit subjects use the `docs:` prefix. Follow the owner's instructions on when to commit and push.

**Definition of done.** Run each check in section 10 of the plan and show its output as evidence. Do not claim a check passed without its output.

Part A:

1. `git diff --stat origin/main...HEAD` lists only the four Part A files, less any declined.
2. `git diff origin/main...HEAD -- README.md` shows no change in the pitch paragraphs or "Further reading".
3. The relative-link command prints nothing.
4. The external-link command prints `200` for every link, with the two stated exceptions, each confirmed as section 10 says.
5. `grep -n 'NOTE:' CODE_OF_CONDUCT.md` prints nothing.
6. After merge, the community profile lists `readme`, `license`, `contributing`, and `code_of_conduct_file`, less any declined.

Part B:

7. #1 is `CLOSED COMPLETED`.
8. The cold read succeeds, with its transcript in your summary.
9. Checks 3 and 4 pass with the `docs/` files present.
10. Each command in the Part B documents is shown with the output of running it.

End with a summary that lists every document as written or declined, what you changed in the plan in step 1, any difference between issue #1 and what you documented, and the go-public items that remain open.
