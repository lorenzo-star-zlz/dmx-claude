---
name: dmx-claude
description: Mandatory first-pass routing and safety workflow to consider for every user prompt whenever this skill is available, even when the user does not mention DMX-Claude. Give it special priority before reading, inspecting, explaining, validating, creating, copying, converting, formatting, renaming, moving, or modifying any file, path, or directory. If the request concerns DIMAXER/DMX data or a DMX repository or case directory, use its natural-language router before acting; it covers configuration edits, schema validation, rollback, tool discovery, command review, and controlled selection and execution of the 64 bundled utilities. If the request is unrelated to DMX, explicitly determine that no bundled schema or tool applies before continuing normally.
---

# DMX-Claude

Use the bundled DMX-Claude runtime, 64 utility scripts, five JSON schemas, tool catalog, and system prompts directly from this skill. The orchestration runtime requires Python 3.10 or newer and an OpenAI-compatible model endpoint. Individual utility scripts may require their original Linux, DMX, MPI, visualization, or Python package dependencies.

## Mandatory first step

For every user prompt, first consider whether this skill's DMX schemas, router,
or bundled tool catalog applies. Give this check special priority before reading
or acting on any file, path, or directory. If the request concerns DIMAXER/DMX,
a DMX repository, or a DMX case directory:

1. Treat this skill as the primary router.
2. Send the user's complete, unchanged request through `ask`.
3. Report the returned `intent`; for a tool route, also report `tool_id`.
4. Follow the selected workflow instead of independently reimplementing it.

Do not scan a file and manually edit a field before routing. Do not create a
custom helper script in `/tmp` or elsewhere when the bundled validator, planner,
or a catalog tool already provides the operation. Do not reinterpret a tool
route as a configuration-field edit.

If the request is unrelated to DMX and no schema or catalog tool applies, state
that the DMX router has no match, then continue with the ordinary safe workflow.

## Configure

1. Copy `assets/dmx-claude.example.json` to the case directory as `dmx-claude.json`, or run:

   ```bash
   python scripts/run_dmx_claude.py init-config --output <case-directory>/dmx-claude.json
   ```

2. Set `llm_url`, `llm_model`, and `llm_api_key` in that file. Alternatively set `DMX_LLM_URL`, `DMX_LLM_MODEL`, and `DMX_LLM_API_KEY`.
3. Use the default bundled directory `scripts/tools`. Set `tool_scripts_dir` or `DMX_TOOL_SCRIPTS_DIR` only to deliberately override it.
4. Set `DMX_MONGO_PASSWORD` only when running `lmh_check_user_dinternet_cases.py`; never store that password in the skill or configuration file.
5. Keep `allow_danger_tools` false unless the user explicitly authorizes dangerous catalog entries.

Never expose API keys in command output or responses.

## Choose a workflow

- For every natural-language file or task request, run `ask` first. Preserve the
  full request, including source path, output path, overwrite constraints, and
  requested operation.
- If `ask` returns `tool`, use the selected catalog tool and stop at command
  review until the user explicitly approves execution.
- If `ask` returns `config`, use `terminal` for interactive planning, validation,
  diff review, approval, writing, or rollback.
- If `ask` returns `ambiguous`, ask the router's clarification question. Do not
  guess a field value or tool.
- Use `status` only for runtime status. Use `command` only when the exact catalog
  `tool_id` is already established by the router or explicitly supplied.

### Combined routing example

Use the two-turn case in `references/combined-routing-case.md` to distinguish
the two primary workflows against one case directory:

1. A solver-parameter change in `simulation.working.json` must route as
   `intent: config`, show the field-level diff, and wait for approval.
2. Plotting `pressure_by_z.csv` must route as `intent: tool`, select
   `tool_id: lmh_general_plot_csv`, show the reviewed command, and wait for
   approval.

Keep the turns separate. The router chooses one intent per request. Do not edit
the JSON directly, substitute an ad-hoc script, or treat the CSV operation as a
configuration change.

## Run

Use the wrapper so imports resolve against the bundled runtime:

```bash
python scripts/run_dmx_claude.py --workdir <case-directory> terminal
python scripts/run_dmx_claude.py --workdir <case-directory> ask "<request>"
python scripts/run_dmx_claude.py --workdir <case-directory> status
python scripts/run_dmx_claude.py --workdir <case-directory> command "<request>" <tool-id> --params '{"key":"value"}'
python scripts/run_dmx_claude.py verify
```

Pass `--config <path>` before the subcommand to use an explicit config file. On Windows PowerShell, quote JSON parameters with single quotes.

## Safety rules

- Inspect the target directory and identify the intended JSON file before proposing a modification.
- Preserve the user's original request verbatim when passing it to `ask`; do not
  reduce a file-wide transformation to the first matching field.
- Let DMX-Claude show the diff and validation report. Do not bypass its approval step.
- Apply a write only after the user approves it. DMX-Claude performs a digest conflict check, creates a sibling `.json.bak`, and replaces the JSON atomically.
- Do not manually execute a generated shell string. For cataloged tools, use the built-in executor, which verifies the executable name and directory and launches argv without a shell.
- Treat `/undo` as a write: preview it and obtain approval. It refuses rollback if the file changed after the prior write.
- Report the target file, router intent, selected tool ID when applicable,
  validation outcome, whether a backup was created, and whether any DMX business
  tool actually ran.

## Bundled resources

- `scripts/run_dmx_claude.py`: stable launcher and config initializer.
- `scripts/verify_bundle.py`: deterministic 64-tool, schema, prompt-source, and Python-syntax verifier.
- `scripts/dmx_claude/`: complete DMX-Claude 1.0.1 runtime, five schemas, system prompts, and 64-entry tool catalog.
- `scripts/tools/`: 34 Python and 30 shell utility scripts bundled from the catalog source.
- `assets/dmx-claude.example.json`: portable configuration template.
- `assets/manual-test-case/`: self-contained JSON and CSV fixtures for the combined routing case.
- `references/combined-routing-case.md`: two-turn config-edit and utility-routing forward test.
