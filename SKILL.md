---
name: syn-session
description: Sync a user's own local Codex session provider metadata across state_5.sqlite and matching rollout logs.
---

# Syn_session

Use this skill when the user wants to normalize or migrate their own local session metadata, especially the `model_provider` field in `~/.codex/state_5.sqlite` and the matching `session_meta` entry in each rollout JSONL file.

## Scope

- Only touch the current user's local Codex data.
- Require an explicit target provider before writing anything.
- Keep the database row and rollout log in sync for the same thread id.

## Workflow

1. Inspect `~/.codex/state_5.sqlite` and find the thread rows to update.
2. Prefer a dry run first when the target set is broad.
3. Update `threads.model_provider`, plus `updated_at` and `updated_at_ms`.
4. Patch the matching rollout JSONL line where `payload.id` matches the thread id.
5. Optionally mirror the same change into provider-sync backup copies when the user asks for that.
6. Report a short summary with updated, skipped, missing-rollout, and error counts.

## Implementation

Use `scripts/sync_session_provider.py` for the actual update. It should support:

- `--provider <name>` for the target provider
- `--thread-id <id>` for a single session
- `--from-provider <name>` for a filtered batch
- `--dry-run`
- `--mirror-backups` when backup state copies should also be updated

## Guardrails

- Do not infer that other local accounts are in scope just because they exist on the machine.
- Do not rewrite unrelated thread fields.
- If a rollout file is missing or malformed, skip it and keep going.
