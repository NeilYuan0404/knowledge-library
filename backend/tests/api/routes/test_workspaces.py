import uuid

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core.config import settings
from tests.utils.user import create_random_user, user_authentication_headers
from tests.utils.utils import random_email, random_lower_string

WORKSPACES = f"{settings.API_V1_STR}/workspaces"


def test_administrator_creates_workspace(
    client: TestClient, administrator_token_headers: dict[str, str]
) -> None:
    name = f"Engineering {random_lower_string()}"
    r = client.post(
        f"{WORKSPACES}/", headers=administrator_token_headers, json={"name": name}
    )
    assert r.status_code == 200
    workspace = r.json()
    assert workspace["name"] == name
    assert workspace["id"]


def create_workspace(client: TestClient, headers: dict[str, str]) -> dict[str, str]:
    r = client.post(
        f"{WORKSPACES}/",
        headers=headers,
        json={"name": f"Workspace {random_lower_string()}"},
    )
    assert r.status_code == 200
    return r.json()


def test_creating_workspace_with_name_in_use_is_refused(
    client: TestClient, administrator_token_headers: dict[str, str]
) -> None:
    existing = create_workspace(client, administrator_token_headers)
    r = client.post(
        f"{WORKSPACES}/",
        headers=administrator_token_headers,
        json={"name": f"  {existing['name'].upper()} "},
    )
    assert r.status_code == 409
    assert r.json()["detail"] == "A Workspace with this name already exists"


def test_administrator_renames_workspace(
    client: TestClient, administrator_token_headers: dict[str, str]
) -> None:
    workspace = create_workspace(client, administrator_token_headers)
    new_name = f"Renamed {random_lower_string()}"
    r = client.patch(
        f"{WORKSPACES}/{workspace['id']}",
        headers=administrator_token_headers,
        json={"name": new_name},
    )
    assert r.status_code == 200
    assert r.json()["name"] == new_name
    r = client.get(
        f"{WORKSPACES}/{workspace['id']}", headers=administrator_token_headers
    )
    assert r.json()["name"] == new_name


def test_renaming_workspace_to_its_own_name_in_other_case_is_allowed(
    client: TestClient, administrator_token_headers: dict[str, str]
) -> None:
    workspace = create_workspace(client, administrator_token_headers)
    r = client.patch(
        f"{WORKSPACES}/{workspace['id']}",
        headers=administrator_token_headers,
        json={"name": workspace["name"].upper()},
    )
    assert r.status_code == 200
    assert r.json()["name"] == workspace["name"].upper()


def test_renaming_workspace_to_name_in_use_is_refused(
    client: TestClient, administrator_token_headers: dict[str, str]
) -> None:
    workspace = create_workspace(client, administrator_token_headers)
    other = create_workspace(client, administrator_token_headers)
    r = client.patch(
        f"{WORKSPACES}/{workspace['id']}",
        headers=administrator_token_headers,
        json={"name": other["name"]},
    )
    assert r.status_code == 409
    assert r.json()["detail"] == "A Workspace with this name already exists"


def test_renaming_missing_workspace_is_not_found(
    client: TestClient, administrator_token_headers: dict[str, str]
) -> None:
    r = client.patch(
        f"{WORKSPACES}/{uuid.uuid4()}",
        headers=administrator_token_headers,
        json={"name": f"Renamed {random_lower_string()}"},
    )
    assert r.status_code == 404
    assert r.json()["detail"] == "Workspace not found"


def user_ids_in(
    client: TestClient, headers: dict[str, str], workspace_id: str
) -> set[str]:
    r = client.get(f"{WORKSPACES}/{workspace_id}/users", headers=headers)
    assert r.status_code == 200
    return {user["id"] for user in r.json()["data"]}


def test_administrator_adds_user_to_several_workspaces(
    client: TestClient, administrator_token_headers: dict[str, str], db: Session
) -> None:
    user = create_random_user(db)
    first = create_workspace(client, administrator_token_headers)
    second = create_workspace(client, administrator_token_headers)
    for workspace in (first, second):
        r = client.put(
            f"{WORKSPACES}/{workspace['id']}/users/{user.id}",
            headers=administrator_token_headers,
        )
        assert r.status_code == 200

    assert user_ids_in(client, administrator_token_headers, first["id"]) == {
        str(user.id)
    }
    assert user_ids_in(client, administrator_token_headers, second["id"]) == {
        str(user.id)
    }


def test_adding_a_user_twice_keeps_one_membership(
    client: TestClient, administrator_token_headers: dict[str, str], db: Session
) -> None:
    user = create_random_user(db)
    workspace = create_workspace(client, administrator_token_headers)
    for _ in range(2):
        r = client.put(
            f"{WORKSPACES}/{workspace['id']}/users/{user.id}",
            headers=administrator_token_headers,
        )
        assert r.status_code == 200
    r = client.get(
        f"{WORKSPACES}/{workspace['id']}/users", headers=administrator_token_headers
    )
    assert r.json()["count"] == 1


def test_administrator_removes_user_from_one_workspace_only(
    client: TestClient, administrator_token_headers: dict[str, str], db: Session
) -> None:
    user = create_random_user(db)
    first = create_workspace(client, administrator_token_headers)
    second = create_workspace(client, administrator_token_headers)
    for workspace in (first, second):
        client.put(
            f"{WORKSPACES}/{workspace['id']}/users/{user.id}",
            headers=administrator_token_headers,
        )

    r = client.delete(
        f"{WORKSPACES}/{first['id']}/users/{user.id}",
        headers=administrator_token_headers,
    )
    assert r.status_code == 200

    assert user_ids_in(client, administrator_token_headers, first["id"]) == set()
    assert user_ids_in(client, administrator_token_headers, second["id"]) == {
        str(user.id)
    }


def test_adding_missing_user_is_not_found(
    client: TestClient, administrator_token_headers: dict[str, str]
) -> None:
    workspace = create_workspace(client, administrator_token_headers)
    r = client.put(
        f"{WORKSPACES}/{workspace['id']}/users/{uuid.uuid4()}",
        headers=administrator_token_headers,
    )
    assert r.status_code == 404
    assert r.json()["detail"] == "User not found"


def test_adding_user_to_missing_workspace_is_not_found(
    client: TestClient, administrator_token_headers: dict[str, str], db: Session
) -> None:
    user = create_random_user(db)
    r = client.put(
        f"{WORKSPACES}/{uuid.uuid4()}/users/{user.id}",
        headers=administrator_token_headers,
    )
    assert r.status_code == 404
    assert r.json()["detail"] == "Workspace not found"


def signed_in_user(
    client: TestClient, administrator_token_headers: dict[str, str]
) -> tuple[str, dict[str, str]]:
    """Create a User through the API and return their id and sign-in headers."""
    email = random_email()
    password = random_lower_string()
    r = client.post(
        f"{settings.API_V1_STR}/users/",
        headers=administrator_token_headers,
        json={"email": email, "password": password},
    )
    assert r.status_code == 200
    headers = user_authentication_headers(client=client, email=email, password=password)
    return r.json()["id"], headers


def add_to_workspace(
    client: TestClient, headers: dict[str, str], workspace_id: str, user_id: str
) -> None:
    r = client.put(f"{WORKSPACES}/{workspace_id}/users/{user_id}", headers=headers)
    assert r.status_code == 200


def my_workspace_ids(client: TestClient, headers: dict[str, str]) -> set[str]:
    r = client.get(f"{WORKSPACES}/mine", headers=headers)
    assert r.status_code == 200
    body = r.json()
    assert body["count"] == len(body["data"])
    return {workspace["id"] for workspace in body["data"]}


def test_user_sees_exactly_the_workspaces_they_belong_to(
    client: TestClient, administrator_token_headers: dict[str, str]
) -> None:
    user_id, headers = signed_in_user(client, administrator_token_headers)
    first = create_workspace(client, administrator_token_headers)
    second = create_workspace(client, administrator_token_headers)
    create_workspace(
        client, administrator_token_headers
    )  # the User does not belong to it
    add_to_workspace(client, administrator_token_headers, first["id"], user_id)
    add_to_workspace(client, administrator_token_headers, second["id"], user_id)

    assert my_workspace_ids(client, headers) == {first["id"], second["id"]}


def test_user_in_no_workspace_sees_none(
    client: TestClient, administrator_token_headers: dict[str, str]
) -> None:
    create_workspace(client, administrator_token_headers)
    _, headers = signed_in_user(client, administrator_token_headers)

    assert my_workspace_ids(client, headers) == set()


def test_user_reads_a_workspace_they_belong_to(
    client: TestClient, administrator_token_headers: dict[str, str]
) -> None:
    user_id, headers = signed_in_user(client, administrator_token_headers)
    workspace = create_workspace(client, administrator_token_headers)
    add_to_workspace(client, administrator_token_headers, workspace["id"], user_id)

    r = client.get(f"{WORKSPACES}/{workspace['id']}", headers=headers)
    assert r.status_code == 200
    assert r.json()["name"] == workspace["name"]


def test_user_cannot_see_a_workspace_they_do_not_belong_to(
    client: TestClient, administrator_token_headers: dict[str, str]
) -> None:
    _, headers = signed_in_user(client, administrator_token_headers)
    workspace = create_workspace(client, administrator_token_headers)

    r = client.get(f"{WORKSPACES}/{workspace['id']}", headers=headers)
    # The same answer as for a Workspace that does not exist, so it is not revealed
    assert r.status_code == 404
    assert r.json()["detail"] == "Workspace not found"


def test_administrator_deletes_workspace_and_its_memberships_end(
    client: TestClient, administrator_token_headers: dict[str, str]
) -> None:
    user_id, headers = signed_in_user(client, administrator_token_headers)
    workspace = create_workspace(client, administrator_token_headers)
    kept = create_workspace(client, administrator_token_headers)
    add_to_workspace(client, administrator_token_headers, workspace["id"], user_id)
    add_to_workspace(client, administrator_token_headers, kept["id"], user_id)

    r = client.delete(
        f"{WORKSPACES}/{workspace['id']}", headers=administrator_token_headers
    )
    assert r.status_code == 200

    r = client.get(
        f"{WORKSPACES}/{workspace['id']}", headers=administrator_token_headers
    )
    assert r.status_code == 404
    assert my_workspace_ids(client, headers) == {kept["id"]}
    # The name is free again
    r = client.post(
        f"{WORKSPACES}/",
        headers=administrator_token_headers,
        json={"name": workspace["name"]},
    )
    assert r.status_code == 200


def test_deleting_missing_workspace_is_not_found(
    client: TestClient, administrator_token_headers: dict[str, str]
) -> None:
    r = client.delete(
        f"{WORKSPACES}/{uuid.uuid4()}", headers=administrator_token_headers
    )
    assert r.status_code == 404
    assert r.json()["detail"] == "Workspace not found"


def test_administrator_lists_every_workspace(
    client: TestClient, administrator_token_headers: dict[str, str]
) -> None:
    workspace = create_workspace(client, administrator_token_headers)
    r = client.get(f"{WORKSPACES}/", headers=administrator_token_headers)
    assert r.status_code == 200
    body = r.json()
    assert body["count"] >= 1
    assert workspace["id"] in {w["id"] for w in body["data"]}


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("post", "/"),
        ("get", "/"),
        ("patch", "/{workspace_id}"),
        ("delete", "/{workspace_id}"),
        ("get", "/{workspace_id}/users"),
        ("put", "/{workspace_id}/users/{user_id}"),
        ("delete", "/{workspace_id}/users/{user_id}"),
    ],
)
def test_user_who_is_not_administrator_cannot_manage_workspaces(
    client: TestClient,
    administrator_token_headers: dict[str, str],
    method: str,
    path: str,
) -> None:
    user_id, headers = signed_in_user(client, administrator_token_headers)
    workspace = create_workspace(client, administrator_token_headers)
    # Belonging to the Workspace grants no right to manage it
    add_to_workspace(client, administrator_token_headers, workspace["id"], user_id)

    r = client.request(
        method,
        WORKSPACES + path.format(workspace_id=workspace["id"], user_id=user_id),
        headers=headers,
        json={"name": f"Taken over {random_lower_string()}"},
    )
    assert r.status_code == 403
    assert r.json()["detail"] == "The User doesn't have enough privileges"
    assert user_ids_in(client, administrator_token_headers, workspace["id"]) == {
        user_id
    }
    r = client.get(
        f"{WORKSPACES}/{workspace['id']}", headers=administrator_token_headers
    )
    assert r.json()["name"] == workspace["name"]


def test_memberships_remain_when_user_is_disabled_and_re_enabled(
    client: TestClient, administrator_token_headers: dict[str, str]
) -> None:
    email = random_email()
    password = random_lower_string()
    r = client.post(
        f"{settings.API_V1_STR}/users/",
        headers=administrator_token_headers,
        json={"email": email, "password": password},
    )
    user_id = r.json()["id"]
    workspace = create_workspace(client, administrator_token_headers)
    add_to_workspace(client, administrator_token_headers, workspace["id"], user_id)

    for is_active in (False, True):
        r = client.patch(
            f"{settings.API_V1_STR}/users/{user_id}",
            headers=administrator_token_headers,
            json={"is_active": is_active},
        )
        assert r.status_code == 200
        assert user_ids_in(client, administrator_token_headers, workspace["id"]) == {
            user_id
        }

    headers = user_authentication_headers(client=client, email=email, password=password)
    assert my_workspace_ids(client, headers) == {workspace["id"]}


@pytest.mark.parametrize("name", ["", "   ", "x" * 256])
def test_workspace_name_must_be_one_to_255_characters(
    client: TestClient, administrator_token_headers: dict[str, str], name: str
) -> None:
    r = client.post(
        f"{WORKSPACES}/", headers=administrator_token_headers, json={"name": name}
    )
    assert r.status_code == 422


def test_workspace_name_is_stored_without_surrounding_spaces(
    client: TestClient, administrator_token_headers: dict[str, str]
) -> None:
    name = f"Sales {random_lower_string()}"
    r = client.post(
        f"{WORKSPACES}/",
        headers=administrator_token_headers,
        json={"name": f"  {name}  "},
    )
    assert r.status_code == 200
    assert r.json()["name"] == name
