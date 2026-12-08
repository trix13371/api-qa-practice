"""Validate the documented default deployment over real HTTP, without logging tokens."""
import json
from pathlib import Path
import pytest

from jsonschema import Draft202012Validator, FormatChecker, ValidationError

SCHEMA = json.loads((Path(__file__).resolve().parents[1] / "contracts/responses.schema.json").read_text())
Draft202012Validator.check_schema(SCHEMA)


def validator(name):
    return Draft202012Validator({**SCHEMA, "$ref": f"#/$defs/{name}"}, format_checker=FormatChecker())


def test_task_schema_rejects_numeric_boolean():
    with pytest.raises(ValidationError):
        validator("Task").validate({"id": 1, "title": "Control", "completed": 1})


def response_contract(response, name, status):
    assert response.status_code == status
    validator("RequestId").validate(response.headers["X-Request-ID"])
    assert response.headers["Cache-Control"] == "no-store"
    if status == 204:
        assert response.content == b""
        return
    assert response.headers["Content-Type"].startswith("application/json")
    try:
        validator(name).validate(response.json())
    except ValidationError as error:
        # A broken Login response could contain a real ephemeral token: omit instance values.
        raise AssertionError(f"{name} contract failed: {error.validator} at {list(error.absolute_path)}") from None


def test_response_contracts_cover_the_whole_http_lifecycle(api_url, anonymous_http):
    client = anonymous_http
    response_contract(client.get(api_url + "/health", timeout=3), "Health", 200)
    credentials = {"username": "schema_user", "password": "Synthetic_password_123!"}
    response_contract(client.post(api_url + "/users", json=credentials, timeout=3), "User", 201)
    login = client.post(api_url + "/auth/login", json=credentials, timeout=3)
    response_contract(login, "Login", 200)
    headers = {"Authorization": "Bearer " + login.json()["access_token"]}
    created = client.post(api_url + "/tasks", headers=headers, json={"title": "Сверить контракт"}, timeout=3)
    response_contract(created, "Task", 201)
    task_url = api_url + "/tasks/" + str(created.json()["id"])
    response_contract(client.get(api_url + "/tasks", headers=headers, timeout=3), "TaskList", 200)
    response_contract(client.get(task_url, headers=headers, timeout=3), "Task", 200)
    response_contract(client.patch(task_url, headers=headers, json={"completed": True}, timeout=3), "Task", 200)
    response_contract(client.delete(task_url, headers=headers, timeout=3), None, 204)
    empty = client.get(api_url + "/tasks", headers=headers, timeout=3)
    response_contract(empty, "TaskList", 200)
    assert empty.json() == []
    response_contract(client.post(api_url + "/auth/logout", headers=headers, timeout=3), None, 204)


@pytest.mark.parametrize("method,path,body,status,authenticated", [
    ("GET", "/tasks", None, 401, False),
    ("GET", "/tasks/999999", None, 404, True),
    ("POST", "/tasks", {"title": None}, 400, True),
    ("POST", "/users", {"username": "qa_owner", "password": "Synthetic_password_123!"}, 409, False),
    ("POST", "/tasks", {"title": "X" * (65 * 1024)}, 413, True),
    ("PUT", "/tasks", {}, 405, True),
])
def test_error_response_contracts(api_url, http, anonymous_http, method, path, body, status, authenticated):
    client = http if authenticated else anonymous_http
    response_contract(client.request(method, api_url + path, json=body, timeout=3), "Error", status)


@pytest.mark.parametrize("name,sample", [
    ("Task", {"id": 1, "title": "Task"}),
    ("Task", {"id": "1", "title": "Task", "completed": False}),
    ("Task", {"id": True, "title": "Task", "completed": False}),
    ("Task", {"id": 1, "title": None, "completed": False}),
    ("Task", {"id": 1, "title": "Task", "completed": None}),
    ("Task", {"id": 1, "title": "Task", "completed": "false"}),
    ("Task", {"id": 1, "title": "Task", "completed": False, "owner_id": 2}),
    ("Task", {"id": 1, "title": "\u0000Task", "completed": False}),
    ("Task", {"id": 1, "title": "  \t", "completed": False}),
    ("User", {"id": 1, "username": "qa_user", "password_hash": "must-not-leak"}),
    ("Login", {"access_token": "synthetic", "token_type": "Bearer", "expires_in": "3600"}),
    ("Login", {"access_token": None, "token_type": "Bearer", "expires_in": 3600}),
    ("Error", {"error": "Rejected", "debug": "must-not-leak"}),
    ("Health", {"status": "down"}),
    ("RequestId", "invalid-uuid"),
])
def test_schema_oracles_reject_malformed_samples(name, sample):
    with pytest.raises(ValidationError):
        validator(name).validate(sample)
