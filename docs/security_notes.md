# Security Notes — CareerPilot AI

## Controls Implemented
1. **Secrets Hygiene**: Secrets load strictly from `.env` (gitignored); `/api/v1/settings` returns configuration booleans only, never credential values.
2. **Encryption at Rest**: Gmail OAuth access and refresh tokens are encrypted with Fernet symmetric encryption (`TOKEN_ENCRYPTION_KEY`) before persisting to SQLite.
3. **OAuth CSRF Defense**: HMAC-signed expiring `state` parameter validated in `/api/v1/gmail/callback`.
4. **Least-Privilege Gmail Scopes**: Requests only `gmail.send` initially; `gmail.readonly` for reply tracking requires a separate explicit authorization action.
5. **Explicit Send Gate**: Sending is blocked (`403`) unless `application.status == 'approved'`, `approved_at` is set, AND `confirm_send == True`. Duplicate sends are blocked by status + `gmail_message_id` checks.
6. **Upload Validation**: Resumes are restricted to `.pdf`/`.docx`, checked for max size, verified via magic bytes (`%PDF-` / `PK\x03\x04`), renamed with UUIDs, and protected against path traversal (`ensure_within_directory`).
7. **Prompt-Injection Isolation**: External job descriptions are treated strictly as untrusted data, sanitized for control characters and tag-escape attempts, scanned for override phrases, and fenced inside `<untrusted_job_data>`. External content can never trigger email sending or override LLM grounding rules.
8. **CSV Formula Injection Prevention**: Exported CSV cells starting with `=`, `+`, `-`, `@`, `\t`, or `\r` are prefixed with `'`.
9. **Security Headers & CORS**: Responses emit `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, and `Referrer-Policy: strict-origin-when-cross-origin`. CORS allows only configured local origins.
10. **Honest Failure Modes**: Missing API keys, missing EMSCAD dataset, missing OAuth credentials, and unverified postings never degrade into fabricated jobs, fake emails, or fake accuracy claims.
11. **Structured Redacted Logging**: JSON log formatter redacts tokens, API keys, secrets, and bearer headers automatically.
