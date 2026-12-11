# Security policy

Alexa Surface Manager reuses Alexa Media Player (AMP) session material to
access an Amazon account. Reports, logs and support attachments may reveal
information about your household, devices or credentials.

## Reporting a vulnerability

Use **Security → Report a vulnerability** on GitHub if available. Otherwise
use the private contact channel provided to beta testers. If neither is
available, request a private contact without posting any vulnerability details.
Keep security reports out of public issues, discussions and pull requests.

Describe the affected version, what you expected and the observed behavior
using synthetic data. Reports are handled on a best-effort basis during
testing, with no guaranteed response time.

## Redaction checklist

Remove the following from any shared material.

- Cookies, CSRF values, tokens, authorization headers and session files.
- Email addresses, account identifiers, endpoint IDs, appliance IDs and group IDs.
- Real device and room names, addresses, local paths and network details.
- Raw Amazon payloads and report files from your configured output directory.
- Identifying information in screenshots, document metadata and embedded links.

Keep complete reports on your own system. Review even redacted diagnostics
before sharing. Provide a minimal synthetic example whenever possible.

## Access and changes

- Restrict access to trusted Home Assistant administrators. Public exposure
  of the API or integration panel is unsupported.
- The panel and its HTTP endpoints check administrator privileges. Equivalent
  checks for direct service calls remain to be verified. Treat any unexpected
  access to account data or changes as a security report.
- Review proposed changes first. Direct calls such as renaming a device
  use `execute: true` alone. Other actions, including deletion, require
  `confirm: true` as well. The panel requires `EXECUTE` for execution.
  These flags record intent. They do not authenticate the caller.
- Report any bypass of an action's documented checks, exposure of secrets,
  unexpected edits to AMP-owned session files or unauthorized changes during
  setup, reload or removal.

Changes to Amazon's private interfaces can cause ordinary compatibility
failures. Report these through [support](SUPPORT.md) unless they expose
sensitive data or cause unauthorized access or changes.
