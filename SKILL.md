---
name: dmx-claude
description: Safely inspect, plan, validate, and apply natural-language changes to DIMAXER/DMX JSON configuration files, or select and run cataloged DMX utility scripts with explicit approval. Use for DMX simulation JSON editing, schema validation, configuration rollback, DMX tool discovery, command review, or execution of configured external DMX scripts.
---

# DMX-Claude

Use the bundled DMX-Claude runtime directly from this skill. It requires Python 3.10 or newer and an OpenAI-compatible model endpoint; it has no third-party Python dependencies.

## Configure

1. Copy `assets/dmx-claude.example.json` to the case directory as `dmx-claude.json`, or run:

   ```bash
   python scripts/run_dmx_claude.py init-config --output <case-directory>/dmx-claude.json
   ```

2. Set `llm_url`, `llm_model`, and `llm_api_key` in that file. Alternatively set `DMX_LLM_URL`, `DMX_LLM_MODEL`, and `DMX_LLM_API_KEY`.
3. Set `tool_scripts_dir` or `DMX_TOOL_SCRIPTS_DIR` to the directory containing the real DMX utility executables when tool execution is needed. The bundled catalog describes these utilities, but the external executables are not bundled.
4. Keep `allow_danger_tools` false unless the user explicitly authorizes dangerous catalog entries.

Never expose API keys in command output or responses.

## Choose a workflow

- For an interactive JSON edit, rollback, or reviewed tool execution, run `terminal` in the target case directory. This is the only workflow that can approve and apply a planned JSON write.
- For a read-only status check or proposal, use `status`, `ask`, or `command`.
- Prefer `ask` to classify and plan a natural-language request. Use `command` only when the exact catalog tool ID is already known.

## Run

Use the wrapper so imports resolve against the bundled runtime:

```bash
python scripts/run_dmx_claude.py --workdir <case-directory> terminal
python scripts/run_dmx_claude.py --workdir <case-directory> ask "<request>"
python scripts/run_dmx_claude.py --workdir <case-directory> status
python scripts/run_dmx_claude.py --workdir <case-directory> command "<request>" <tool-id> --params '{"key":"value"}'
```

Pass `--config <path>` before the subcommand to use an explicit config file. On Windows PowerShell, quote JSON parameters with single quotes.

## Safety rules

- Inspect the target directory and identify the intended JSON file before proposing a modification.
- Let DMX-Claude show the diff and validation report. Do not bypass its approval step.
- Apply a write only after the user approves it. DMX-Claude performs a digest conflict check, creates a sibling `.json.bak`, and replaces the JSON atomically.
- Do not manually execute a generated shell string. For cataloged tools, use the built-in executor, which verifies the executable name and directory and launches argv without a shell.
- Treat `/undo` as a write: preview it and obtain approval. It refuses rollback if the file changed after the prior write.
- Report the target file, validation outcome, whether a backup was created, and whether any external tool actually ran.

## Bundled resources

- `scripts/run_dmx_claude.py`: stable launcher and config initializer.
- `scripts/dmx_claude/`: complete DMX-Claude 1.0.1 runtime, schemas, and tool catalog.
- `assets/dmx-claude.example.json`: portable configuration template.
