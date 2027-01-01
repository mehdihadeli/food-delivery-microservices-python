<!-- CODEGRAPH_START -->
## CodeGraph

In repositories indexed by CodeGraph (a `.codegraph/` directory exists at the repo root), reach for it BEFORE grep/find or reading files when you need to understand or locate code:

- **MCP tool** (when available): `codegraph_codegraph_explore` answers most code questions in one call — the relevant symbols' verbatim source plus the call paths between them, including dynamic-dispatch hops grep can't follow. Name a file or symbol in the query to read its current line-numbered source. If it's listed but deferred, load it by name via tool search.
- **Shell** (always works): `codegraph explore "<symbol names or question>"` prints the same output.

If there is no `.codegraph/` directory, skip CodeGraph entirely — indexing is the user's decision.

OpenCode puts the MCP server's key in front of each tool's name, so it lists this tool as `codegraph_codegraph_explore` where other agents list `codegraph_explore`; if the server is registered under another key, that key replaces the first `codegraph_`.
<!-- CODEGRAPH_END -->


## OpenSpec workflow

Every user request that adds or changes behavior is one OpenSpec change. Use the `openspec` skill for the steps and for "what next?" questions.

- One user request is one change, however large: a single `openspec/changes/<name>/` covers the whole request.
- Copy-only or styling-only changes that do not alter behavior are exempt from the change requirement.
- Do no feature work outside a change. Capture every stated requirement, edge case, and acceptance criterion in `proposal.md` and `specs/`, and break the work into verifiable tasks in `tasks.md`.
- **IMPORTANT:** Record every file path, repo reference, and architectural style or structure rule the work depends on in `design.md` and `tasks.md`, so later tasks keep them.
- Implement every task in order and check each off in `tasks.md` as it lands. Leave none unchecked without a recorded reason.
- Do not ask for confirmation between tasks. A request to apply a change approves all of its unchecked tasks.
- Pause for the user only on a real blocker: an ambiguous requirement, a destructive or shared-system action, a failed verification that needs a decision, or an approval the user asked for.
- Archive the change once every task is complete. Do not leave a completed change in `openspec/changes/`.
- Start a new change only for a new, separate request.
- Do not add extra markdown docs unless the user asks for them.
