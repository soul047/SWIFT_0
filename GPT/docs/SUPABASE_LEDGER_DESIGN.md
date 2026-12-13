# Supabase Permanent Ledger Design

기준일: 2026-12-04  
상태: design baseline; no Supabase project created.

## 1. Purpose

Supabase PostgreSQL is the central, queryable and durable ledger for SWIFT experiments and operations. It records what was run, by whom (when explicitly identified), with which inputs and binary, what artifacts were produced, what validation occurred, and what failed or was recovered.

It is not the primary store for large HDF5, Restart, frame sequences or final high-volume render intermediates. Those remain on D:\\SWIFT_DATA and independently backed-up archive locations.

## 2. Logical schema

| Table | Purpose | Key fields |
|---|---|---|
| projects | Project/experiment identity | project_id, name, schema_version |
| runs | Canonical simulation run | run_id, project_id, stage, parent_run_id, lifecycle_state |
| run_attempts | One execution attempt | attempt_id, run_id, host_profile, binary_sha, config_sha, started_at, ended_at, exit_code |
| artifacts | Immutable file metadata | artifact_id, run_id, attempt_id, type, uri, bytes, sha256, compression, source_artifact_id |
| artifact_locations | Replicas and storage locations | artifact_id, location_uri, storage_role, verified_at |
| metrics | Selected scientific summaries | run_id, time, particle_count, mass, energy, bound_fraction, validation_status |
| events | Append-only event journal | event_id, idempotency_key, run_id, attempt_id, event_type, severity, occurred_at, payload_redacted |
| incidents | Operational incidents | incident_id, run_id, attempt_id, category, state, severity, evidence_uri, resolution_event_id |
| render_jobs | Offline render requests/results | job_id, source_run_id, renderer_version, width, height, encoded_fps, unique_state_count, output_artifact_id |
| backups | Backup and restore evidence | backup_id, artifact_id, destination, sha256, restore_test_state, verified_at |
| schema_migrations | Applied migration history | version, checksum, applied_at |

Schema migrations must be checked into Git. Avoid schema changes made only in the hosted dashboard.

## 3. Lifecycle and integrity

- RUN_ID, attempt_id, event_id, artifact_id and idempotency_key have unique constraints.
- RUN_ID is generated/reserved locally before execution. Supabase is the central ledger, but not the sole lock manager.
- runs has a constrained lifecycle (planned, running, completed, failed, interrupted, quarantined, archive_verified). Transitions are validated.
- events is append-only. Do not edit or delete historical event rows during normal operations; add correction or resolution events.
- artifacts metadata is immutable after registration; a changed file becomes a new artifact/version with a new hash.
- Store SHA-256, byte size, file type, compression, original/derived relation and location for each artifact.
- Record current hash and historical baseline status separately. Never claim a newly computed hash proves an older file was unchanged.

## 4. Local outbox and offline behavior

WSL ext4 holds the local Registry, locks and durable event outbox. A small SQLite journal or append-only JSONL outbox may be used after a separate design decision and tests.

1. Wrapper writes a local event with stable event_id/idempotency_key before attempting remote sync.
2. Remote insert goes through the single `t14_ingest_event` RPC. The RPC uses idempotency constraints and never overwrites immutable event payloads. PCs do not direct-upsert tables.
3. On network/DB failure, event remains pending locally and the job records the sync failure.
4. Reconnect replays pending events; duplicate delivery has one logical effect.
5. Local reservation/lock must still reject duplicate RUN_ID even if Supabase is offline.
6. Production run policy should fail closed if durable local reservation cannot be written. Any offline execution exception requires an explicit logged user approval.

High-frequency telemetry is sampled/aggregated. Full process logs and large traces remain files on D:.

## 5. Operations and incident records

Capture run/build/viewer/render events, process identifiers, start/end, exit/signal, CPU/RAM/disk, heartbeat, last progress, last log time, errors, traceback/log URI, artifact verification, copy/restore and recovery.

Use suspected_stall or suspected_deadlock until evidence confirms a deadlock. A process that remains alive is not necessarily progressing. No automatic kill or Flask restart.

Redact tokens, API keys, passwords, service-role keys, signed URLs and sensitive local secrets before persistence.

## 6. Security

- Create the project under the user's/minhoo's Supabase account; the user performs account creation and connection approval.
- Enable RLS for application-facing tables by default.
- Use least-privilege roles and policies; separate read-only dashboard access from writer/service operations.
- PCs use a host-scoped limited JWT plus the anon public key and may only execute `t14_ingest_event`; table direct DML is denied.
- Service-role key is server-side migration/admin only, never on a PC, in Git, browser JavaScript, command logs or manifests.
- Local credentials use a permission-restricted environment file/secret store, excluded from Git.
- Test both allowed and denied access with separate identities before connecting SWIFT.
- Do not assume backup/PITR/retention features; verify them against the selected plan.
- Keep schema migrations and sanitized examples in Git; never commit real credentials.

## 7. Cost and data-volume control

- PostgreSQL stores small metadata, summaries and sampled event telemetry, not particle arrays.
- No default upload of HDF5, Restart, PNG sequences or intermediate raw frames to Supabase Storage.
- Store artifact URI/path, SHA-256, bytes, media type, compression and validation state.
- Keep only selected scientific metrics in metrics; do not write every particle coordinate into relational rows.
- Monitor database size, event row growth, egress and backups after a pilot.

## 8. Acceptance tests

- RLS positive/negative tests pass.
- Duplicate RUN_ID, attempt_id and event_id are rejected or idempotently handled.
- Events survive DB/network outage in local outbox and sync after recovery.
- Redaction tests prove secrets do not enter database/logs.
- Backup and restore exercise is successful.
- A failed, interrupted and successful fixture run are all queryable by RUN_ID.
- No large scientific/render artifact is uploaded to the database by default.
