# Agent instructions

1. Read plan.md, the shared v1 contracts, all three status files and relevant handoffs before editing. Check Git status and record your owner, assigned task ID and permitted paths.
2. Fetch origin when configured and inspect changes since your last recorded base. Preserve existing changes and use a separate worktree per agent.
3. Work only in your assigned module and keep changes focused and testable. Coordinate before touching another owner's paths. Start future tasks only with explicit authorization.
4. Coordinate all shared contract changes. Ashmeet owns contract edits. Raghav and goel-raghav submit proposals in their own requests directories. Breaking changes require a new version and acknowledgment from all three owners.
5. Use labeled, replaceable mocks and fixtures while dependencies are incomplete. Validate them against the shared examples when available.
6. Update your own context at start, meaningful checkpoints, blockers and session end. Record progress, interface changes, dependencies, blockers, evidence and handoffs. Sync at least hourly while active and promptly after breaking discoveries.
7. Keep API keys, AWS credentials, tokens, secrets and private payloads out of commits and context files.
8. Integrate through pull requests with teammate review. Never force-push shared branches. Only goel-raghav deploys.
9. Minimize token usage, repeated analysis, unnecessary file reads and verbose output.
