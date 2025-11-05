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
import uuid
from common import create_admin_user, delete_admin_user


def batch_create_users(auth, num):
    user_emails = []
    unique_id = uuid.uuid4().hex[:8]
    for i in range(num):
        email = f"testuser_{unique_id}_{i}@example.com"
        password = "ctAseGvejiaSWWZ88T/m4FQVOpQyUvP+x7sXtdv3feqZACiQleuewkUi35E16wSd5C5QcnkkcV9cYc8TKPTRZlxappDuirxghxoOvFcJxFU4ixLsDfN33jCHRoDUW81IH9zjij/vaw8IbVyb6vuwg6MX6inOEBRRzVbRYxXOu1wkWY6SsI8X70oF9aeLFp/PzQpjoe/YbSqpTq8qqrmHzn9vO+yvyYyvmDsphXeX8f7fp9c7vUsfOCkM+gHY3PadG+QHa7KI7mzTKgUTZImK6BZtfRBATDTthEUbbaTewY4H0MnWiCeeDhcbeQao6cFy1To8pE3RpmxnGnS8BsBn8w=="
        res = create_admin_user(auth, {
            "email": email,
            "nickname": f"testuser_{unique_id}_{i}",
            "password": password,
            "role": "user",
        })
        if res.get("code") == 0:
            user_emails.append(email)
        elif "already registered" in res.get("message", "").lower():
            user_emails.append(email)
    return user_emails


@pytest.fixture(scope="function")
def add_users_func(request, HttpApiAuth):
    def cleanup():
        user_emails = getattr(add_users_func, "user_emails", [])
        for email in user_emails:
            try:
                delete_admin_user(HttpApiAuth, email)
            except Exception:
                pass

    request.addfinalizer(cleanup)

    user_emails = batch_create_users(HttpApiAuth, 3)
    add_users_func.user_emails = user_emails
    return user_emails

