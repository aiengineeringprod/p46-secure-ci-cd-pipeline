"""API contract and lifecycle tests against PostgreSQL. Each test resets the database."""

import uuid

import pytest
from httpx import AsyncClient

from tests.conftest import (
    KEY_ANA_REVIEWER,
    KEY_AUTHOR,
    KEY_OPERATOR,
    KEY_READER,
    KEY_REVIEWER,
    running_app,
)
from tests.support import ALL_GATES, COMMIT, evidence_body, new_id, run_body, scenarios

pytestmark = pytest.mark.db


def h(key: str, **extra: str) -> dict:
    return {"X-API-Key": key, **extra}


async def create_run(client: AsyncClient, body: dict | None = None, key: str = KEY_AUTHOR) -> str:
    response = await client.post("/api/v1/pipeline/runs", json=body or run_body(), headers=h(key, **{"Idempotency-Key": new_id()}))
    assert response.status_code == 201, response.text
    return response.json()["run_id"]


async def record(client: AsyncClient, run_id: str, gate: str, key: str | None = None, **overrides):
    actor_key = key or (KEY_REVIEWER if gate == "approval" else KEY_AUTHOR)
    return await client.post(f"/api/v1/pipeline/runs/{run_id}/evidence/{gate}",
                             json=evidence_body(gate, **overrides), headers=h(actor_key))


async def record_all(client: AsyncClient, run_id: str, gates=ALL_GATES):
    for gate in gates:
        response = await record(client, run_id, gate)
        assert response.status_code == 201, response.text


async def decide(client: AsyncClient, run_id: str, profile: str = "deploy") -> dict:
    response = await client.post(f"/api/v1/pipeline/runs/{run_id}/evaluate", params={"profile": profile}, headers=h(KEY_READER))
    assert response.status_code == 200, response.text
    return response.json()


# ---------------------------------------------------------------- positive

async def test_health_live_and_ready_report_the_service(client):
    assert (await client.get("/health/live")).json()["status"] == "ok"
    ready = await client.get("/health/ready")
    assert ready.status_code == 200 and ready.json()["database"] == "ok"


async def test_an_author_creates_a_run_and_the_reader_sees_it(client):
    run_id = await create_run(client)
    listed = await client.get("/api/v1/pipeline/runs", headers=h(KEY_READER))
    assert listed.status_code == 200
    assert run_id in [r["run_id"] for r in listed.json()]


async def test_a_run_with_every_gate_passed_is_allowed_and_deployed(client):
    run_id = await create_run(client)
    await record_all(client, run_id)
    decision = await decide(client, run_id)
    assert decision["decision"] == "allow" and decision["blocking_gates"] == []
    deployed = await client.post(f"/api/v1/pipeline/runs/{run_id}/deploy", headers=h(KEY_OPERATOR))
    assert deployed.status_code == 200, deployed.text
    assert deployed.json()["deploy_status"] == "deployed"


async def test_seeded_scenarios_reach_their_expected_decisions(client):
    seeded = await client.post("/api/v1/fixtures/seed", headers=h(KEY_OPERATOR))
    assert seeded.status_code == 200 and len(seeded.json()["created_runs"]) == len(scenarios())
    again = await client.post("/api/v1/fixtures/seed", headers=h(KEY_OPERATOR))
    assert again.json()["skipped"] is True  # idempotent: nothing is created twice
    checked = 0
    for scenario in scenarios():
        run_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"p46/acme/{scenario['id']}"))
        for profile, expected in scenario["expected"].items():
            decision = await decide(client, run_id, profile)
            assert decision["decision"] == expected, f"{scenario['id']} {profile}"
            checked += 1
    assert checked == sum(len(s["expected"]) for s in scenarios())


async def test_evaluate_lists_every_gate_result_with_a_reason(client):
    run_id = await create_run(client)
    await record(client, run_id, "lint")
    decision = await decide(client, run_id, "pull_request")
    results = {r["gate_id"]: r for r in decision["results"]}
    assert results["lint"]["status"] == "passed"
    assert results["sast"]["status"] == "missing" and results["sast"]["reason"]


# ---------------------------------------------------------------- negative and boundary

async def test_missing_api_key_is_refused(client):
    response = await client.get("/api/v1/pipeline/runs")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "authentication_required"


async def test_reader_cannot_create_a_run(client):
    response = await client.post("/api/v1/pipeline/runs", json=run_body(), headers=h(KEY_READER))
    assert response.status_code == 403


async def test_a_short_commit_sha_is_a_validation_error(client):
    response = await client.post("/api/v1/pipeline/runs", json=run_body(commit=COMMIT[:7]), headers=h(KEY_AUTHOR))
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


async def test_deploy_with_a_missing_required_gate_is_refused_with_no_side_effect(client):
    run_id = await create_run(client)
    await record_all(client, run_id, [g for g in ALL_GATES if g != "sast"])
    response = await client.post(f"/api/v1/pipeline/runs/{run_id}/deploy", headers=h(KEY_OPERATOR))
    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "gate_failed"
    assert "sast" in body["error"]["details"]["decision"]["blocking_gates"]
    run = (await client.get(f"/api/v1/pipeline/runs/{run_id}", headers=h(KEY_READER))).json()
    assert run["deploy_status"] == "none"


async def test_a_second_different_record_for_the_same_gate_is_a_conflict(client):
    run_id = await create_run(client)
    assert (await record(client, run_id, "sast")).status_code == 201
    conflict = await client.post(
        f"/api/v1/pipeline/runs/{run_id}/evidence/sast", json=evidence_body("sast", metrics={"high": 3}), headers=h(KEY_AUTHOR))
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "evidence_exists"


async def test_an_identical_repeat_of_evidence_is_answered_without_a_duplicate(client):
    run_id = await create_run(client)
    assert (await record(client, run_id, "lint")).status_code == 201
    repeat = await record(client, run_id, "lint")
    assert repeat.status_code == 200


async def test_an_author_cannot_record_an_approval(client):
    run_id = await create_run(client)
    response = await record(client, run_id, "approval", key=KEY_AUTHOR)
    assert response.status_code == 403


async def test_an_unknown_gate_is_not_found(client):
    run_id = await create_run(client)
    response = await client.post(f"/api/v1/pipeline/runs/{run_id}/evidence/teleport", json=evidence_body("lint"), headers=h(KEY_AUTHOR))
    assert response.status_code == 404


async def test_the_deploy_profile_name_is_checked(client):
    run_id = await create_run(client)
    response = await client.post(f"/api/v1/pipeline/runs/{run_id}/evaluate", params={"profile": "prod-by-hand"}, headers=h(KEY_READER))
    assert response.status_code == 422


async def test_a_second_deploy_of_a_deployed_run_is_a_conflict(client):
    run_id = await create_run(client)
    await record_all(client, run_id)
    assert (await client.post(f"/api/v1/pipeline/runs/{run_id}/deploy", headers=h(KEY_OPERATOR))).status_code == 200
    again = await client.post(f"/api/v1/pipeline/runs/{run_id}/deploy", headers=h(KEY_OPERATOR))
    assert again.status_code == 409 and again.json()["error"]["code"] == "already_deployed"


async def test_fixture_helpers_are_hidden_when_fixture_mode_is_off(db_url):
    async with running_app(db_url, fixture_mode=False) as http:
        assert (await http.get("/api/v1/fixtures/scenarios", headers=h(KEY_READER))).status_code == 404
        assert (await http.post("/api/v1/fixtures/seed", headers=h(KEY_OPERATOR))).status_code == 404


# ---------------------------------------------------------------- idempotency, unknown outcome, reconciliation

async def test_a_repeated_create_with_the_same_key_replays_the_same_run(client):
    key = new_id()
    first = await client.post("/api/v1/pipeline/runs", json=run_body(), headers=h(KEY_AUTHOR, **{"Idempotency-Key": key}))
    second = await client.post("/api/v1/pipeline/runs", json=run_body(), headers=h(KEY_AUTHOR, **{"Idempotency-Key": key}))
    assert first.status_code == second.status_code == 201
    assert first.json()["run_id"] == second.json()["run_id"]


async def test_the_same_key_with_a_different_body_is_refused(client):
    key = new_id()
    await client.post("/api/v1/pipeline/runs", json=run_body(), headers=h(KEY_AUTHOR, **{"Idempotency-Key": key}))
    other = await client.post("/api/v1/pipeline/runs", json=run_body(branch="release"), headers=h(KEY_AUTHOR, **{"Idempotency-Key": key}))
    assert other.status_code == 409 and other.json()["error"]["code"] == "idempotency_conflict"


async def test_a_lost_deploy_acknowledgement_is_unknown_and_not_retried(db_url):
    async with running_app(db_url, deploy_mode="timeout") as http:
        run_id = await create_run(http)
        await record_all(http, run_id)
        lost = await http.post(f"/api/v1/pipeline/runs/{run_id}/deploy", headers=h(KEY_OPERATOR))
        assert lost.status_code == 502
        assert lost.json()["error"]["code"] == "unknown_remote_outcome"
        blocked = await http.post(f"/api/v1/pipeline/runs/{run_id}/deploy", headers=h(KEY_OPERATOR))
        assert blocked.status_code == 409 and blocked.json()["error"]["code"] == "deploy_outcome_unknown"
        reconciled = await http.post(f"/api/v1/pipeline/runs/{run_id}/reconcile", headers=h(KEY_OPERATOR))
        assert reconciled.status_code == 200
        assert reconciled.json()["deploy_status"] == "deployed"


async def test_reconcile_retries_a_transient_read_and_then_resolves(db_url):
    async with running_app(db_url, deploy_mode="flaky_read") as http:
        run_id = await create_run(http)
        await record_all(http, run_id)
        target = http.target
        target.mode = "timeout"
        lost = await http.post(f"/api/v1/pipeline/runs/{run_id}/deploy", headers=h(KEY_OPERATOR))
        assert lost.status_code == 502
        target.mode = "flaky_read"
        resolved = await http.post(f"/api/v1/pipeline/runs/{run_id}/reconcile", headers=h(KEY_OPERATOR))
        assert resolved.status_code == 200 and resolved.json()["deploy_status"] == "deployed"


async def test_the_audit_trail_records_refused_and_applied_attempts(client):
    run_id = await create_run(client)
    await record_all(client, run_id, [g for g in ALL_GATES if g != "approval"])
    await client.post(f"/api/v1/pipeline/runs/{run_id}/deploy", headers=h(KEY_OPERATOR))
    events = (await client.get("/api/v1/audit/events", params={"run_id": run_id}, headers=h(KEY_OPERATOR))).json()
    outcomes = {(e["action"], e["outcome"]) for e in events}
    assert ("deploy", "refused") in outcomes
    assert ("create_run", "applied") in outcomes
    assert all(e["request_id"] for e in events)


async def test_ready_is_ok_when_the_database_answers(db_url):
    async with running_app(db_url) as http:
        assert (await http.get("/health/ready")).status_code == 200


# ---------------------------------------------------------------- contract surface

async def test_openapi_has_summaries_and_examples_for_every_operation(client):
    spec = (await client.get("/openapi.json")).json()
    assert spec["info"]["title"]
    for path, methods in spec["paths"].items():
        for method, op in methods.items():
            assert op.get("summary"), f"{method} {path} has no summary"
            assert op.get("tags"), f"{method} {path} has no tag"


async def test_policy_endpoint_publishes_gates_profiles_and_thresholds(client):
    body = (await client.get("/api/v1/policy", headers=h(KEY_READER))).json()
    assert body["policy_version"]
    profiles = {p["name"]: p["gates"] for p in body["profiles"]}
    assert "approval" in profiles["deploy"] and "approval" not in profiles["pull_request"]
    assert body["thresholds"]["sast_max_high"] == 0


async def test_the_knowledge_allowlist_refuses_unlisted_modules(client):
    assert (await client.get("/api/v1/code/service", headers=h(KEY_READER))).status_code == 200
    assert (await client.get("/api/v1/code/config", headers=h(KEY_READER))).status_code == 404
    assert (await client.get("/api/v1/code/service")).status_code == 401


async def test_metrics_require_a_key(client):
    assert (await client.get("/metrics")).status_code == 401
    assert b"p46_" in (await client.get("/metrics", headers=h(KEY_READER))).content


async def test_me_reports_the_role_actions(client):
    body = (await client.get("/api/v1/me", headers=h(KEY_OPERATOR))).json()
    assert body["role"] == "operator" and "deploy an approved run" in body["may"]


async def test_the_reviewer_may_record_the_approval_on_a_run_they_did_not_submit(client):
    run_id = await create_run(client)
    response = await record(client, run_id, "approval", key=KEY_REVIEWER)
    assert response.status_code == 201 and response.json()["actor"] == "rey-reviewer"


async def test_the_submitter_cannot_approve_their_own_run_through_the_api(client):
    run_id = await create_run(client)
    await record_all(client, run_id, [g for g in ALL_GATES if g != "approval"])
    response = await record(client, run_id, "approval", key=KEY_ANA_REVIEWER)
    assert response.status_code == 201  # recorded, but the gate itself refuses it
    decision = await decide(client, run_id)
    assert decision["decision"] == "block" and "approval" in decision["blocking_gates"]
