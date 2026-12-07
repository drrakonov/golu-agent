# Golu

An autonomous CLI debugging agent built from scratch in Python using `uv` and the Groq SDK. Point Golu at a local repository via `.env`, and it runs the test suite, reads failing tests and source files, patches bugs using exact string replacement, and re-runs tests to verify every fix.

## How It Works

1. Runs the target repository's test suite to capture failing assertions and tracebacks.
2. Explores the codebase and reads relevant test and source files.
3. Applies targeted patches to source files only.
4. Re-runs tests after editing and returns a concise summary once all tests pass.

## Tools

| Tool | Purpose |
| --- | --- |
| `run_tests` | Executes the repository test suite and returns the exit code and output. |
| `list_files` | Lists files in a directory with optional recursion and extension filters. |
| `read_file` | Reads files in paginated 200-line chunks from a given starting line. |
| `edit_file` | Performs verbatim string replacement (insert, update, delete) on existing files. |

## Built-in Guardrails

- **Workspace isolation:** Every file path is resolved and restricted to `TARGET_REPOSITORY`.
- **Test-file protection:** Blocks edits to files inside `tests/` or matching `test_*.py` / `*_test.py`.
- **Exact-match patching:** Rejects ambiguous, missing, empty, or no-op replacements to prevent unintended file rewrites.
- **Loop protection:** Stops automatically if the agent hits `MAX_STEPS` (15) or repeats the same tool call 3 times in a row.

## Project Structure

- `main.py`: Interactive CLI entry point.
- `agent.py`: Groq orchestration loop, JSON tool schemas, and loop detection (`openai/gpt-oss-120b`).
- `tools.py`: Sandboxed local filesystem and test-runner tools.
- `config.py`: Loads and validates `TARGET_REPOSITORY` from `.env` at startup.

## Setup

1. Install dependencies with `uv`:
   ```bash
   uv sync
   ```

2. Create a `.env` file in the project root:
   ```env
   GROQ_API_KEY=your_groq_api_key
   TARGET_REPOSITORY=/absolute/path/to/target-repo
   ```

## Usage

```bash
uv run main.py
```

When prompted, enter a task such as:

```text
Run the tests and fix all bugs in the repository.
```