# Security policy (draft)

## Reporting a vulnerability
Please do not open a public issue. Use GitHub's "Report a vulnerability" (private vulnerability
reporting must be enabled by a repo admin) or email [SECURITY CONTACT: add an address the team monitors].
We aim to acknowledge reports within [N] days. This is a student project: response times are best effort.

## What matters most here
- Webhook handling: HMAC-SHA256 verification over the raw body, replay protection by delivery id.
- Pull-request content is untrusted input: the analysis never loads a repository's own ESLint config,
  runs tools with a scrubbed environment, resource limits and path protections.
- Secrets: GitHub App private key, webhook secret, internal secret and Supabase keys live only in
  environment variables. Never commit them.
- Prompt injection is a design risk for any future AI step; the AI has no authority to approve or merge.

## Known limits (see docs/architecture.md, "Known remaining gaps")
- Analysis subprocesses are hardened but this is NOT a container/network sandbox.
- No Vercel-side durable webhook inbox yet: an event that never reaches the backend is lost until redelivered.
- Nothing has been verified against a real GitHub App/Supabase/Render/Vercel deployment yet.
