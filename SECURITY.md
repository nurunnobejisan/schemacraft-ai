# Security policy

## Supported versions

| Version | Supported |
| --- | --- |
| `2.x` | ✅ |
| `< 2.0` | ❌ |

## Reporting a vulnerability

Please **do not** open a public issue for security problems.

1. Email **jisan@razibmarketing.net** with the subject `schemacraft-ai security`.
2. Include: affected version/commit, reproduction steps, and the impact you observed.
3. Expect an acknowledgement within **72 hours** and a status update within **7 days**.

If you prefer, you can also use GitHub's private *Report a vulnerability* flow on the
**Security** tab of this repository.

## Scope notes

- The crawler performs outbound HTTP requests against URLs supplied by the operator.
  SSRF-style reports are in scope when an attacker can make the service reach an
  internal address it should not.
- Optional AI enrichment providers are configured by the operator through environment
  variables. Leaked-credential reports are in scope; model-quality opinions are not.
- Structured data is emitted under a strict grounding policy: missing fields are
  recorded in `needs_input` instead of being fabricated. "The generated JSON-LD is
  wrong for my site" is a bug report, not a vulnerability — please open an issue.

Please give us a reasonable window to ship a fix before public disclosure.
