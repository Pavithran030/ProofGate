# Security Policy

ProofGate is a **report-only** pull request evidence tool. It is designed to avoid executing contributor code on the host, while acknowledging explicit trust boundaries in its current release.

## Supported versions

| Version | Status | Security fixes |
| --- | --- | --- |
| `v1.0.1` | Beta (report-only, Python/`pytest` primary) | Best-effort via patch releases |
| `< 1.0.1` | Earlier beta and development builds | Unsupported |

## Reporting a vulnerability

Please **do not** open a public GitHub issue for security vulnerabilities.

Instead, report vulnerabilities privately via GitHub Security Advisories ("Report a vulnerability") on [Pavithran030/ProofGate](https://github.com/Pavithran030/ProofGate/security/advisories/new). Include:

- Affected commit SHA or package version
- Minimal synthetic reproduction steps (never include real secrets or unauthorized target repositories)
- Impact and suggested mitigation if known

## Known threat boundaries and limitations

- **Guest output is untrusted (`trust_level: "untrusted"`).** The guest runner currently executes inside the same Python/Node/Go process environment as contributor test code. A malicious test can fabricate `/work/outcomes.json`. Do not use ProofGate as a sole merge gate or required security check.
- **Independent worker validation remains open.** The December 2026 Linux/KVM proof of concept exercised synthetic replay, offline execution, timeout cleanup and bundle checks. The controller enforces diskless, offline (`-nic none`), non-root guest execution with bounded CPU, memory, PIDs, workspace, timeout, and output caps, and never falls back to host execution. Treat public hostile workloads as unsupported until independent live isolation testing passes on your worker environment.
- **Target-owned configuration only.** Always load `.proofgate.yml` from the trusted target commit (default) or an independently reviewed `--config` file. Never pass a contributor-controlled file to `--config` or `--worker`.
- **No persistent self-hosted runners for public forks.** Do not attach persistent self-hosted GitHub runners carrying secrets or host access to untrusted `pull_request` workflows.
- **Avoid `pull_request_target`.** ProofGate's advisory workflow triggers on `pull_request` with `contents: read` and `persist-credentials: false`.
