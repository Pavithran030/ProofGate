# Architecture decisions

ProofGate records immutable Git revisions, the configuration digest, worker profile fingerprint, execution cell, repeat index, observed test identities and execution state. The pytest adapter normalizes observations. The pure policy evaluator compares the same records under class-aware and strict rules. The benchmark can recompute both decisions from SQLite evidence.

The owner's Docker-free requirement supersedes the original Docker design. Each execution attempt now targets a disposable QEMU/KVM guest on an unprivileged Linux worker. Controller-only operations work without that worker. Omitted or failed mandatory execution produces an explicit evidence gap. The guest output is untrusted and all GitHub reporting is advisory.

The source specification and research reference list remain intact. The current implementation supports the Python pilot. Live VM integration, held-out research results and production security review remain open.
