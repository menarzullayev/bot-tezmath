# Security Policy

## Supported versions

Only the `main` branch and the images built from it are supported.

## Reporting a vulnerability

Do not open a public issue or pull request for a security problem.
Report it privately to the repository owner (menarzullayev) through GitHub's private vulnerability reporting, or by direct message.
Include the affected service, steps to reproduce, and the expected impact.

## Handling secrets

- Secrets are never committed. `.env.example` holds placeholders only; `.sops.yaml` encrypts any committed secret file with age.
- The CI secret scan (gitleaks) runs on every pull request.
- If a secret is exposed, rotate it first, then remove it from the history.
