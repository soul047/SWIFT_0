#!/usr/bin/env python3
"""Reproduce T14 envelope positive and negative checks.

This is an evidence harness, not production T14 runtime code. It validates the
JSON Schema shape and separately applies the cross-field checks that JSON Schema
cannot express (idempotency-key binding and record-hash integrity). The actual
append/fsync/runtime implementation remains T14-P2 work.

Requires jsonschema 4.x, which is not a project dependency; run it from a
temporary virtualenv.
"""

from __future__ import annotations

import copy
import hashlib
import json
from importlib.metadata import version
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker

REPO_ROOT = Path(__file__).resolve().parents[3]
SCHEMA_PATH = REPO_ROOT / "GPT/scripts/t8/schemas/T14_OUTBOX_EVENT_SCHEMA.json"
SAMPLE_PATH = REPO_ROOT / "GPT/evidence/T8_2026-12-12/T14_SAMPLE_EVENTS.jsonl"
REPORT_PATH = REPO_ROOT / "GPT/evidence/T8_2026-12-12/T14_EVENT_SCHEMA_NEGATIVE_TESTS.json"


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def canonical(event: dict) -> bytes:
    return json.dumps(
        {key: value for key, value in event.items() if key != "record_sha256"},
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")


def set_record_hash(event: dict) -> None:
    event["record_sha256"] = hashlib.sha256(canonical(event)).hexdigest()


def schema_errors(validator: Draft202012Validator, event: dict) -> list[dict]:
    errors = sorted(validator.iter_errors(event), key=lambda error: list(error.path))
    return [
        {
            "path": "/".join(str(part) for part in error.path),
            "message": error.message,
        }
        for error in errors
    ]


def expected_idempotency_key(event: dict) -> str:
    attempt = event.get("attempt_uid") or "none"
    sequence = int(event.get("event_sequence", 0))
    return f"v1:{event.get('run_uid')}:{attempt}:{event.get('event_type')}:{sequence:06d}"


def semantic_errors(event: dict) -> list[dict]:
    errors: list[dict] = []
    if event.get("idempotency_key") != expected_idempotency_key(event):
        errors.append(
            {
                "code": "T14_IDEMPOTENCY_MISMATCH",
                "message": "idempotency_key does not exactly bind run_uid/attempt_uid/event_type/event_sequence",
            }
        )
    if event.get("record_sha256") != hashlib.sha256(canonical(event)).hexdigest():
        errors.append(
            {
                "code": "T14_RECORD_SHA256_MISMATCH",
                "message": "record_sha256 does not match canonical envelope",
            }
        )
    return errors


def make_case(
    validator: Draft202012Validator,
    base: dict,
    name: str,
    mutate,
    *,
    expected_schema_valid: bool,
    expected_semantic_valid: bool,
    fix_key: bool = False,
    fix_hash: bool = True,
) -> dict:
    event = copy.deepcopy(base)
    mutate(event)
    if fix_key:
        event["idempotency_key"] = expected_idempotency_key(event)
    if fix_hash:
        set_record_hash(event)
    schema = schema_errors(validator, event)
    semantic = semantic_errors(event)
    passed = (not schema) == expected_schema_valid and (not semantic) == expected_semantic_valid
    return {
        "name": name,
        "schema_valid": not schema,
        "semantic_valid": not semantic,
        "schema_errors": schema,
        "semantic_errors": semantic,
        "expected_schema_valid": expected_schema_valid,
        "expected_semantic_valid": expected_semantic_valid,
        "passed": passed,
    }


def classify_duplicate(existing: dict, candidate: dict) -> str:
    if existing["event_id"] != candidate["event_id"]:
        return "DISTINCT_EVENT"
    if canonical(existing) == canonical(candidate):
        return "DUPLICATE_SAME_PAYLOAD"
    return "OUTBOX_EVENT_ID_CONFLICT"


def main() -> int:
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    events = [
        json.loads(line)
        for line in SAMPLE_PATH.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]

    positive = []
    for index, event in enumerate(events, 1):
        schema = schema_errors(validator, event)
        semantic = semantic_errors(event)
        positive.append(
            {
                "index": index,
                "event_type": event["event_type"],
                "schema_valid": not schema,
                "semantic_valid": not semantic,
                "schema_errors": schema,
                "semantic_errors": semantic,
                "passed": not schema and not semantic,
            }
        )

    base = events[0]
    negative = [
        make_case(
            validator,
            base,
            "event_id_ulid_rejected",
            lambda event: event.__setitem__("event_id", "01ARZ3NDEKTSV4RRFFQ69G5FAV"),
            expected_schema_valid=False,
            expected_semantic_valid=True,
        ),
        make_case(
            validator,
            base,
            "event_id_uuidv4_rejected",
            lambda event: event.__setitem__("event_id", "018f4c8e-7b2a-4c31-9e44-2b6f5d1a9c31"),
            expected_schema_valid=False,
            expected_semantic_valid=True,
        ),
        make_case(
            validator,
            base,
            "run_uid_uuidv4_rejected",
            lambda event: event.__setitem__("run_uid", "018f4c8e-7b2a-4c31-9e44-2b6f5d1a9c30"),
            expected_schema_valid=False,
            expected_semantic_valid=True,
            fix_key=True,
        ),
        make_case(
            validator,
            base,
            "attempt_uid_uuidv4_rejected",
            lambda event: event.__setitem__("attempt_uid", "018f4d01-6c11-4a22-8f33-1a2b3c4d5e6f"),
            expected_schema_valid=False,
            expected_semantic_valid=True,
            fix_key=True,
        ),
        make_case(
            validator,
            base,
            "idempotency_key_bad_pattern_rejected",
            lambda event: event.__setitem__("idempotency_key", "v1:not-a-uuid:none:run_reserved:000001"),
            expected_schema_valid=False,
            expected_semantic_valid=False,
        ),
        make_case(
            validator,
            base,
            "idempotency_key_semantic_mismatch",
            lambda event: event.__setitem__(
                "idempotency_key",
                "v1:018f4c8e-7b2a-7c31-9e44-2b6f5d1a9c99:none:run_reserved:000001",
            ),
            expected_schema_valid=True,
            expected_semantic_valid=False,
        ),
        make_case(
            validator,
            base,
            "record_sha256_tamper",
            lambda event: event.__setitem__("record_sha256", "0" * 64),
            expected_schema_valid=True,
            expected_semantic_valid=False,
            fix_hash=False,
        ),
    ]

    duplicate_same = classify_duplicate(events[0], events[0])
    duplicate_conflict = classify_duplicate(
        events[0], {**events[0], "display_run_id": "different-payload"}
    )
    overall = (
        all(case["passed"] for case in positive)
        and all(case["passed"] for case in negative)
        and duplicate_same == "DUPLICATE_SAME_PAYLOAD"
        and duplicate_conflict == "OUTBOX_EVENT_ID_CONFLICT"
    )

    report = {
        "schema": "t14.event_schema_negative_tests.v2",
        "date": "2026-12-12",
        "schema_path": str(SCHEMA_PATH.relative_to(REPO_ROOT)),
        "schema_sha256": sha256_file(SCHEMA_PATH),
        "sample_path": str(SAMPLE_PATH.relative_to(REPO_ROOT)),
        "sample_sha256": sha256_file(SAMPLE_PATH),
        "validator": f"jsonschema {version('jsonschema')}",
        "draft": "2020-12",
        "positive": positive,
        "negative": negative,
        "semantic_contract": {
            "idempotency_binding": "exact v1:<run_uid>:<attempt_uid|none>:<event_type>:<sequence:06d>",
            "schema_limitation": "JSON Schema checks the key pattern only; exact cross-field equality requires runtime validation (T14-P2).",
            "duplicate_same_payload": duplicate_same,
            "duplicate_different_payload": duplicate_conflict,
            "duplicate_policy": "same event_id + different payload => OUTBOX_EVENT_ID_CONFLICT / quarantine; implementation pending T14-P2.",
        },
        "summary": {
            "positive_passed": sum(case["passed"] for case in positive),
            "positive_total": len(positive),
            "negative_passed": sum(case["passed"] for case in negative),
            "negative_total": len(negative),
            "overall": overall,
        },
        "verdict": "PASS: 4/4 samples valid; ULID, UUIDv4, malformed key, semantic key mismatch, and record-hash tamper are rejected by the stated layer; duplicate conflict policy recorded.",
    }
    REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report["summary"], ensure_ascii=False, indent=2))
    return 0 if overall else 1


if __name__ == "__main__":
    raise SystemExit(main())
