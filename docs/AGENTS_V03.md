# Developer DNA v0.3 alpha walkthrough

Install from a checkout in a private environment. The base package still needs only Python and Git at runtime.

```sh
python -m pip install -e ".[mcp,c]"
dna init --author you@example.org
dna learn --repo /absolute/project
dna semantic --repo /absolute/project --ref HEAD
```

Use the same database throughout. Set DNA_DB to a private absolute path to isolate a trial. Preview uses the current Python intent rules. The commit ID stays local. The model receives only signal names, aggregate changes, file indices, possible line numbers, title category and evidence limitations. The command skips model calls if no signal matches. No prompts include your patch, commit message or local notes.

## Optional proposals

Choose a model available on your server. Run one command with your real endpoint and model. Store the JSON outside public checkouts. The first example uses Ollama chat. The second uses a Chat Completions compatible endpoint. Both require non-streaming JSON responses. Set DNA_OLLAMA_TOKEN or DNA_MODEL_TOKEN respectively only when required by the specified server.

```sh
dna semantic --repo /absolute/project --provider ollama --endpoint http://127.0.0.1:11434/api/chat --model YOUR_MODEL > proposal.json
dna semantic --repo /absolute/project --provider openai-compatible --endpoint https://your-server.example/v1/chat/completions --model YOUR_MODEL > proposal.json
```

Read the JSON and inspect the actual commit. Only a review_needed result can be attached to a decision. The validator compares the commit, current evidence bundle and allowed intent IDs. The generated explanation may still be wrong. A proposal remains separate from your final labels. Edit the following example to reflect what you personally confirmed. Use the exact SHA from the proposal. Declare authorship truthfully. Leave outcome unknown until verified.

```sh
dna attribution --repo /absolute/project --ref SHA --confirm human_corrected
dna decision draft --repo /absolute/project --ref SHA
dna decision save --repo /absolute/project --ref SHA --revision 0 --review-proposal proposal.json --context "input validation" --choice "reject malformed records" --lesson "Check missing fields at ingestion"
dna overview --repo /absolute/project
dna recall --repo /absolute/project --query "input validation"
```

Use the current revision for edits. Omit --review-proposal for manual decisions. More details in [decision memory](DECISIONS.md).

## Agent integration

Set your MCP client's executable to the absolute path to the installed dna command. Use stdio with arguments like these.

```json
{
  "mcpServers": {
    "developer-dna": {
      "command": "/absolute/venv/bin/dna",
      "args": ["--db", "/absolute/private/memory.sqlite3", "serve", "--repo", "/absolute/project"]
    }
  }
}
```

The original two tools are dna_profile() and dna_recall(query, constraints, limit=5). Pass [] for unconstrained lookup. The server opens SQLite read-only per request. Only strictly approved repository patterns and active notes with confirmed human origin both at save time and now are eligible. Overview counts intent hypotheses for active notes, including mixed signals. Recall weights context, choice and lesson token overlap 3, 2 and 1. Chinese bigrams support partial matches. Constraint sets must match exactly. Results include failures and rank by relevance, not safety or success. Limit is 1–20. Clients should cite supporting commits and preserve uncertainty. Keep all execution permissions separate.

## Language support and validation

With the c extra, dna ast recognizes function-level changes in .c and .h via pycparser. Supply self-contained or already preprocessed C. Includes, external typedefs and compiler extensions may fail. No external preprocessor is invoked. Python remains the language for semantic rules and behavior replay. Run python -m unittest discover -s tests -v with both extras installed for the SDK handshake and C tests. Model tests use a temporary loopback HTTP fixture.

Version 0.5 adds [read-only support](REPLAY_SUPPORT.md) via dna_support.
