# Security and privacy notes

## PII masking (model input)

The check agents (`graph/agent.py`) use LangChain's `PIIMiddleware` with the built-in detectors
`email`, `credit_card` and `ip`, strategy `redact` (`[REDACTED_EMAIL]`, ...). It is applied to the
model input only: the user message that contains the track data. Tool results (policy text, URLs,
quotes) are not touched, so citations stay verbatim. There are no custom word lists or regexes.

## Known limits

- **The original form data stays in the graph state.** Only the copy of the data that goes to the
  model is redacted. The unredacted `track` (including `notes`) is stored in the SQLite
  checkpoints (`data/app.db`), appears in the report and in the human-review payload, and is part
  of the LangGraph/LangSmith traces of the run when tracing is on (`LANGSMITH_TRACING`).
- **Phone numbers are not detected.** The built-in detectors do not cover them (nor names,
  postal addresses or free-text personal details). Anything a user writes in `notes` that is not an
  email, credit card number or IP address reaches the model as written.
- **Output is not masked.** The model only sees redacted input, so it cannot repeat the masked
  values, but its output is not scanned.
- The `notes` field is also treated as untrusted data in the prompts (no instructions from it).

Mitigations to consider later: do not store `notes` in checkpoints, disable tracing for runs with
personal data, or add a phone detector with a reviewed pattern.
