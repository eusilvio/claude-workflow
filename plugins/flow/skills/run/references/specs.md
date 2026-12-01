# Specs (descriptions only)

Loaded on demand from step 1 of the `run` skill.


**Default (Workflow runtime):** start one `flow:flow-specs` Workflow for all
the descriptions, as the paragraph "With the Workflow runtime" below says.

**Classic runtime** (`--classic`, `--live`, `--headless`): spawn one `flow:spec`
per description, up to `--jobs` at a time, all in the same message:

```
Agent(subagent_type: "flow:spec", description: "Spec: <short>",
      prompt: "Arguments for the issue skill: `<description>`")      # fix:
Agent(subagent_type: "flow:spec", description: "Spec: <short>",
      prompt: "Arguments for the feature skill: `<description>`")    # feat:
```

In local mode append ` --local` to the arguments and, for a backlog item,
the line `Backlog source: <file>:<line>` to the prompt (it goes into the
spec's `--source`).

**With `--office`** (or `--realtime`), a spec has no issue number yet and the office only
draws items in `flowctl`: register a placeholder per description *before*
spawning its spec - `$F init 9000<k> stage=spec kind=<fix|feat> note="spec:
<short>"` (k = 01, 02...) - so the spec agent shows in the SPEC sector. When
its `ISSUE:<n>` (or `SKIPPED`/`FAILED`) arrives, `$F done 9000<k> done` before
`$F init <n>`.

**With the Workflow runtime** (the default), do not spawn them: start one Workflow with
`name: "flow:flow-specs"` (fallback `scriptPath:
${CLAUDE_PLUGIN_ROOT}/workflows/flow-specs.js`, see workflow.md) and `args` = an
array of `{ kind: "fix" | "feat", description, local, source }` (source =
`<file>:<line>` for a backlog item), end your turn and wait for its
notification. It returns one `{ description, line, files }` per item: `line`
is the spec's verdict line and `files` the paths it touches (the script gets
both as structured output) - read them as below.

**Spec review (`--review-spec`, `feat:` items only).** After a feature's
`ISSUE:<n>`, spawn `flow:spec-reviewer` ("Review spec <n>.", background, in
parallel with the other reviews). `SPECREVIEW:OK` -> on to the gate.
`SPECREVIEW:CHANGES <k>` -> spawn `flow:spec` again with "Arguments for the
feature skill: apply the review of spec <n>" and the reviewer's table
verbatim; it revises the body with `flowctl.py spec edit <n>`, posts the
`Spec review:` comment with what it accepted and rejected, and ends with
`ISSUE:<n>` again. One review round per item; a finding that needs the user
becomes an open decision for the gate.

Specs run in the foreground (they are the input of everything else). From
each report take the last line and the `FILE:` lines:

- `ISSUE:<n>` -> `$F init <n> stage=queued kind=<fix|feat> source=<backlog-line or "">`
  and `$F files <n> <paths...>`.
- `PIPELINE:SKIPPED|FAILED <reason>` -> no issue exists; record it for the
  final report (and mark the backlog line `?` or `!`).

For existing issues: `$F init <n> stage=queued`, then read the body once
(`$F spec body <n>`) and register every repo path it
cites with `$F files <n> ...` (paths in backticks or `path:line` form).
