#
#  Copyright 2025 The InfiniFlow Authors. All Rights Reserved.
#
#  Licensed under the Apache License, Version 2.0 (the "License");
#  you may not use this file except in compliance with the License.
#  You may obtain a copy of the License at
#
#      http://www.apache.org/licenses/LICENSE-2.0
#
#  Unless required by applicable law or agreed to in writing, software
#  distributed under the License is distributed on an "AS IS" BASIS,
#  WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
#  See the License for the specific language governing permissions and
#  limitations under the License.
#

import os
import uuid

import pytest
import requests

from configs import HOST_ADDRESS, VERSION


ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "admin@ragflow.io")
ADMIN_PASSWORD_ENCRYPTED = os.getenv("ADMIN_PASSWORD_ENCRYPTED")


def _admin_login() -> dict:
    if not ADMIN_PASSWORD_ENCRYPTED:
        pytest.skip(
            "ADMIN_PASSWORD_ENCRYPTED is not set; provide RSA-encrypted Base64('admin') to run admin HTTP tests."
        )

    url = f"{HOST_ADDRESS}/api/{VERSION}/admin/login"
    resp = requests.post(url=url, json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD_ENCRYPTED})
    data = resp.json()
    assert data.get("code") == 0, data
    # The admin endpoints use the Authorization header returned by login
    auth_header = resp.headers.get("Authorization")
    assert auth_header and isinstance(auth_header, str)
    return {"Authorization": auth_header, "Content-Type": "application/json"}


@pytest.mark.p1
def test_admin_login_basic():
    headers = _admin_login()
    assert "Authorization" in headers


@pytest.mark.p1
def test_list_users():
    headers = _admin_login()
    url = f"{HOST_ADDRESS}/api/{VERSION}/admin/users"
    resp = requests.get(url=url, headers=headers)
    data = resp.json()
    assert data.get("code") == 0, data
    assert isinstance(data.get("data"), list)


@pytest.mark.p2
def test_create_update_delete_user():
    headers = _admin_login()

    # create
    new_email = f"test_{uuid.uuid4().hex[:8]}@ragflow.io"
    url = f"{HOST_ADDRESS}/api/{VERSION}/admin/users"
    payload = {"username": new_email, "password": "Test@12345"}
    resp = requests.post(url=url, headers=headers, json=payload)
    data = resp.json()
    assert data.get("code") == 0, data

    # get details
    url = f"{HOST_ADDRESS}/api/{VERSION}/admin/users/{new_email}"
    resp = requests.get(url=url, headers=headers)
    data = resp.json()
    assert data.get("code") == 0, data

    # update password
    url = f"{HOST_ADDRESS}/api/{VERSION}/admin/users/{new_email}/password"
    resp = requests.put(url=url, headers=headers, json={"new_password": "New@12345"})
    data = resp.json()
    assert data.get("code") == 0, data

    # deactivate and reactivate
    url = f"{HOST_ADDRESS}/api/{VERSION}/admin/users/{new_email}/activate"
    resp = requests.put(url=url, headers=headers, json={"activate_status": "off"})
    data = resp.json()
    assert data.get("code") == 0, data

    resp = requests.put(url=url, headers=headers, json={"activate_status": "on"})
    data = resp.json()
    assert data.get("code") == 0, data

    # delete
    url = f"{HOST_ADDRESS}/api/{VERSION}/admin/users/{new_email}"
    resp = requests.delete(url=url, headers=headers)
    data = resp.json()
    assert data.get("code") == 0, data


@pytest.mark.p2
def test_roles_permission_happy_path():
    headers = _admin_login()
    # list roles
    url = f"{HOST_ADDRESS}/api/{VERSION}/admin/roles"
    resp = requests.get(url=url, headers=headers)
    data = resp.json()
    assert data.get("code") == 0, data

    # create a role
    role_name = f"role_{uuid.uuid4().hex[:6]}"
    resp = requests.post(url=url, headers=headers, json={"role_name": role_name, "description": "e2e"})
    data = resp.json()
    assert data.get("code") == 0, data

    # grant a permission
    perm_url = f"{HOST_ADDRESS}/api/{VERSION}/admin/roles/{role_name}/permission"
    resp = requests.post(
        url=perm_url,
        headers=headers,
        json={"actions": ["read"], "resource": "datasets"},
    )
    data = resp.json()
    assert data.get("code") == 0, data

    # revoke the permission
    resp = requests.delete(
        url=perm_url,
        headers=headers,
        json={"actions": ["read"], "resource": "datasets"},
    )
    data = resp.json()
    assert data.get("code") == 0, data

    # delete role
    del_url = f"{HOST_ADDRESS}/api/{VERSION}/admin/roles/{role_name}"
    resp = requests.delete(url=del_url, headers=headers)
    data = resp.json()
    assert data.get("code") == 0, data


