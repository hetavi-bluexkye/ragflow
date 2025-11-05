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
import pytest
from common import get_admin_user, update_admin_user
from configs import INVALID_API_TOKEN
from libs.auth import RAGFlowHttpApiAuth


@pytest.mark.p1
class TestAuthorization:
    @pytest.mark.parametrize(
        "auth, expected_code, expected_message",
        [
            (None, 0, "`Authorization` can't be empty"),
            (
                RAGFlowHttpApiAuth(INVALID_API_TOKEN),
                109,
                "Authentication error: API key is invalid!",
            ),
        ],
    )
    def test_invalid_auth(self, auth, expected_code, expected_message):
        res = update_admin_user(auth, "test_user@example.com")
        assert res["code"] == expected_code
        assert res["message"] == expected_message


class TestUserUpdate:
    @pytest.mark.parametrize(
        "payload, expected_code, expected_message",
        [
            pytest.param({"nickname": "updated_nickname"}, 0, "", marks=pytest.mark.p1),
            pytest.param({"nickname": ""}, 0, "", marks=pytest.mark.p1),
            pytest.param(lambda e: {"email": f"updated_{e.split('@')[0]}@example.com"}, 0, "", marks=pytest.mark.p1),
            pytest.param({"role": "admin"}, 0, "", marks=pytest.mark.p1),
            pytest.param({"role": "user"}, 0, "", marks=pytest.mark.p1),
            pytest.param({"is_active": True}, 0, "", marks=pytest.mark.p1),
            pytest.param({"is_active": False}, 0, "", marks=pytest.mark.p1),
            pytest.param({"is_active": 1}, 0, "", marks=pytest.mark.p1),
            pytest.param({"is_active": 0}, 0, "", marks=pytest.mark.p1),
            pytest.param({"is_active": "on"}, 0, "", marks=pytest.mark.p1),
            pytest.param({"is_active": "off"}, 0, "", marks=pytest.mark.p1),
            pytest.param({"is_active": "true"}, 0, "", marks=pytest.mark.p1),
            pytest.param({"is_active": "false"}, 0, "", marks=pytest.mark.p1),
            pytest.param({"is_active": "1"}, 0, "", marks=pytest.mark.p1),
            pytest.param({"is_active": "0"}, 0, "", marks=pytest.mark.p1),
            pytest.param({"email": "invalid_email"}, 400, "Invalid email address", marks=pytest.mark.p3),
            pytest.param({"is_active": "invalid"}, 400, "Invalid is_active", marks=pytest.mark.p3),
        ],
    )
    def test_update_fields(self, HttpApiAuth, add_users_func, payload, expected_code, expected_message):
        user_emails = add_users_func
        original_email = user_emails[0]
        
        # Handle callable payloads (like email update that needs the original email)
        if callable(payload):
            actual_payload = payload(original_email)
        else:
            actual_payload = payload
        
        res = update_admin_user(HttpApiAuth, original_email, actual_payload)
        assert res["code"] == expected_code, res
        if expected_code == 0:
            # If email was updated, use the new email; otherwise use the original
            lookup_email = actual_payload.get("email") if "email" in actual_payload else original_email
            res = get_admin_user(HttpApiAuth, lookup_email)
            assert res["code"] == 0
            if "nickname" in actual_payload:
                assert res["data"]["nickname"] == actual_payload.get("nickname")
            if "email" in actual_payload:
                assert res["data"]["email"] == actual_payload.get("email")
            if "role" in actual_payload:
                role_val = str(actual_payload.get("role")).lower()
                expected_is_superuser = (role_val == "admin")
                assert res["data"]["is_superuser"] == expected_is_superuser
            if "is_active" in actual_payload:
                is_active_val = actual_payload.get("is_active")
                if isinstance(is_active_val, bool):
                    expected_active = "1" if is_active_val else "0"
                elif isinstance(is_active_val, (int,)):
                    expected_active = "1" if int(is_active_val) == 1 else "0"
                elif isinstance(is_active_val, str):
                    v = is_active_val.strip().lower()
                    expected_active = "1" if v in {"on", "true", "1"} else "0"
                assert res["data"]["is_active"] == expected_active
        else:
            if expected_message:
                assert expected_message in res["message"]
