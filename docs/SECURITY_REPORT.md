# CareerPilot AI — Security Report

## Implemented & Verified Controls
1. **SSRF Protection** (`security.py:validate_external_url`): Blocks non-HTTP(S), `localhost`, `.local`/`.internal`, loopback, link-local (`169.254.169.254`), RFC1918 private IPs, multicast, and reserved addresses; re-validates HTTP redirects in `check_website_reachable()`.
2. **XXE Protection** (`hidden_opportunities.py`): Rejects XML containing `<!DOCTYPE` or `<!ENTITY`.
3. **Prompt-Injection Containment**: Untrusted external job descriptions are sanitized and fenced inside `<untrusted_job_data>` across Email Generation and Interview Prep. External content can never trigger email sending or override grounding rules.
4. **Explicit Human Approval Invariant**: `ApplicationSafetyAgent` is read-only (`can_send_autonomously: False`). Sending blocks unless `status == 'approved'`, `approved_at` is set, and `confirm_send == True`. Duplicate sends return `400`.
5. **Least-Privilege Gmail OAuth 2.0**: Requests `gmail.send` initially; `gmail.readonly` requires separate consent. OAuth CSRF `state` is HMAC-signed (derived from `TOKEN_ENCRYPTION_KEY` when set).
6. **Encryption at Rest**: Fernet encryption for stored OAuth access and refresh tokens. Zero passwords requested or stored.
7. **Upload Safety**: `.pdf`/`.docx` only, size limit, magic-byte checks (`%PDF-` / `PK\x03\x04`), UUID filenames, path-traversal guard, `nosniff`.
8. **CSV Formula Injection Defense**: Leading `=`, `+`, `-`, `@`, `\t`, `\r` prefixed with `'`.
9. **Zero Secret Exposure**: `.env` gitignored, `/api/v1/settings` returns configuration booleans only, JSON logs redact tokens/keys/bearer strings.

## Remaining Action Items
- Copy `.env.example` to `.env` and set a persistent `TOKEN_ENCRYPTION_KEY` before using real OAuth.
- Keep `GMAIL_DRY_RUN=true` during non-production testing.
- Upgrade `recharts` v2 → v3 in a future maintenance cycle to clear transitive `npm audit` deprecation notices.
