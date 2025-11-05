#
#  Copyright 2024 The InfiniFlow Authors. All Rights Reserved.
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

from flask import request
from flask_login import login_required, current_user

from api import settings
from api.apps import smtp_mail_server
from api.db import UserTenantRole, StatusEnum, FileType
from api.db.db_models import UserTenant, Tenant
from api.db.services.user_service import UserTenantService, UserService, TenantService
from api.db.services.llm_service import get_init_tenant_llm
from api.db.services.tenant_llm_service import TenantLLMService
from api.db.services.file_service import FileService

from common.contants import RetCode
from common.misc_utils import get_uuid
from common.time_utils import delta_seconds
from api.utils.api_utils import get_json_result, validate_request, server_error_response, get_data_error_result
from api.utils.web_utils import send_invite_email


@manager.route("/<tenant_id>/user/list", methods=["GET"])  # noqa: F821
@login_required
def user_list(tenant_id):
    if current_user.id != tenant_id:
        return get_json_result(
            data=False,
            message='No authorization.',
            code=RetCode.AUTHENTICATION_ERROR)

    try:
        users = UserTenantService.get_by_tenant_id(tenant_id)
        for u in users:
            u["delta_seconds"] = delta_seconds(str(u["update_date"]))
        return get_json_result(data=users)
    except Exception as e:
        return server_error_response(e)


@manager.route('/<tenant_id>/user', methods=['POST'])  # noqa: F821
@login_required
@validate_request("email")
def create(tenant_id):
    if current_user.id != tenant_id:
        return get_json_result(
            data=False,
            message='No authorization.',
            code=RetCode.AUTHENTICATION_ERROR)

    req = request.json
    invite_user_email = req["email"]
    invite_users = UserService.query(email=invite_user_email)
    if not invite_users:
        return get_data_error_result(message="User not found.")

    user_id_to_invite = invite_users[0].id
    user_tenants = UserTenantService.query(user_id=user_id_to_invite, tenant_id=tenant_id)
    if user_tenants:
        user_tenant_role = user_tenants[0].role
        if user_tenant_role == UserTenantRole.NORMAL:
            return get_data_error_result(message=f"{invite_user_email} is already in the team.")
        if user_tenant_role == UserTenantRole.OWNER:
            return get_data_error_result(message=f"{invite_user_email} is the owner of the team.")
        return get_data_error_result(
            message=f"{invite_user_email} is in the team, but the role: {user_tenant_role} is invalid.")

    UserTenantService.save(
        id=get_uuid(),
        user_id=user_id_to_invite,
        tenant_id=tenant_id,
        invited_by=current_user.id,
        role=UserTenantRole.INVITE,
        status=StatusEnum.VALID.value)

    if smtp_mail_server and settings.SMTP_CONF:
        from threading import Thread

        user_name = ""
        _, user = UserService.get_by_id(current_user.id)
        if user:
            user_name = user.nickname

        Thread(
            target=send_invite_email,
            args=(invite_user_email, settings.MAIL_FRONTEND_URL, tenant_id, user_name or current_user.email),
            daemon=True
        ).start()

    usr = invite_users[0].to_dict()
    usr = {k: v for k, v in usr.items() if k in ["id", "avatar", "email", "nickname"]}

    return get_json_result(data=usr)


@manager.route('/<tenant_id>/user/<user_id>', methods=['DELETE'])  # noqa: F821
@login_required
def rm(tenant_id, user_id):
    if current_user.id != tenant_id and current_user.id != user_id:
        return get_json_result(
            data=False,
            message='No authorization.',
            code=RetCode.AUTHENTICATION_ERROR)

    try:
        UserTenantService.filter_delete([UserTenant.tenant_id == tenant_id, UserTenant.user_id == user_id])
        return get_json_result(data=True)
    except Exception as e:
        return server_error_response(e)


@manager.route("/list", methods=["GET"])  # noqa: F821
@login_required
def tenant_list():
    try:
        users = UserTenantService.get_tenants_by_user_id(current_user.id)
        for u in users:
            u["delta_seconds"] = delta_seconds(str(u["update_date"]))
        return get_json_result(data=users)
    except Exception as e:
        return server_error_response(e)


@manager.route("/agree/<tenant_id>", methods=["PUT"])  # noqa: F821
@login_required
def agree(tenant_id):
    try:
        UserTenantService.filter_update([UserTenant.tenant_id == tenant_id, UserTenant.user_id == current_user.id],
                                        {"role": UserTenantRole.NORMAL})
        return get_json_result(data=True)
    except Exception as e:
        return server_error_response(e)


@manager.route("/create", methods=["POST"])  # noqa: F821
@login_required
@validate_request("name")
def create_team():
    """Create a new team (tenant)."""
    try:
        req = request.json
        team_name = req["name"]
        owner_user_id = req.get("owner_user_id", current_user.id)
        
        # If owner_user_id is provided, verify it exists
        if owner_user_id != current_user.id:
            owner_user = UserService.filter_by_id(owner_user_id)
            if not owner_user:
                return get_data_error_result(message="Owner user not found.")
        
        # Generate team ID
        team_id = get_uuid()
        
        # Create tenant
        tenant = {
            "id": team_id,
            "name": team_name,
            "llm_id": settings.CHAT_MDL,
            "embd_id": settings.EMBEDDING_MDL,
            "asr_id": settings.ASR_MDL,
            "parser_ids": settings.PARSERS,
            "img2txt_id": settings.IMAGE2TEXT_MDL,
            "rerank_id": settings.RERANK_MDL,
        }
        TenantService.insert(**tenant)
        
        # Create user-tenant relationship with OWNER role
        user_tenant = {
            "tenant_id": team_id,
            "user_id": owner_user_id,
            "invited_by": owner_user_id,
            "role": UserTenantRole.OWNER,
        }
        UserTenantService.insert(**user_tenant)
        
        # Initialize tenant LLM configurations
        tenant_llm = get_init_tenant_llm(team_id)
        if tenant_llm:
            TenantLLMService.insert_many(tenant_llm)
        
        # Create root folder for the tenant
        file_id = get_uuid()
        file = {
            "id": file_id,
            "parent_id": file_id,
            "tenant_id": team_id,
            "created_by": owner_user_id,
            "name": "/",
            "type": FileType.FOLDER.value,
            "size": 0,
            "location": "",
        }
        FileService.insert(**file)
        
        return get_json_result(data={"team_id": team_id, "name": team_name, "owner_user_id": owner_user_id})
    except Exception as e:
        return server_error_response(e)


@manager.route("/<team_id>", methods=["DELETE"])  # noqa: F821
@login_required
def delete_team(team_id):
    """Delete a team (tenant) - soft delete by setting status=0."""
    try:
        # Verify tenant exists
        success, tenant = TenantService.get_by_id(team_id)
        if not success:
            return get_data_error_result(message="Team not found.")
        
        # Verify current user is the owner of the team
        user_tenant = UserTenantService.filter_by_tenant_and_user_id(team_id, current_user.id)
        if not user_tenant or user_tenant.role != UserTenantRole.OWNER:
            return get_json_result(
                data=False,
                message='No authorization. Only team owner can delete the team.',
                code=RetCode.AUTHENTICATION_ERROR)
        
        # Soft delete tenant by setting status=0
        TenantService.filter_update(
            [Tenant.id == team_id],
            {"status": StatusEnum.INVALID.value}
        )
        
        return get_json_result(data=True, message="Team deleted successfully")
    except Exception as e:
        return server_error_response(e)


@manager.route("/<team_id>/users", methods=["POST"])  # noqa: F821
@login_required
def add_team_members(team_id):
    """Add users to a team."""
    try:
        req = request.json
        if not req or 'user_ids' not in req:
            return get_data_error_result(message="user_ids array is required")
        
        user_ids = req['user_ids']
        if not isinstance(user_ids, list) or not user_ids:
            return get_data_error_result(message="user_ids must be a non-empty array")
        
        # Verify team exists
        success, tenant = TenantService.get_by_id(team_id)
        if not success:
            return get_data_error_result(message="Team not found.")
        
        # Verify current user is the owner of the team
        user_tenant = UserTenantService.filter_by_tenant_and_user_id(team_id, current_user.id)
        if not user_tenant or user_tenant.role != UserTenantRole.OWNER:
            return get_json_result(
                data=False,
                message='No authorization. Only team owner can add members.',
                code=RetCode.AUTHENTICATION_ERROR)
        
        added_users = []
        skipped_users = []
        
        for user_id in user_ids:
            # Verify user exists
            user = UserService.filter_by_id(user_id)
            if not user:
                skipped_users.append({"user_id": user_id, "reason": "User not found"})
                continue
            
            # Check if user is already in the team
            existing = UserTenantService.filter_by_tenant_and_user_id(team_id, user_id)
            if existing:
                if existing.role == UserTenantRole.OWNER:
                    skipped_users.append({"user_id": user_id, "reason": "User is the team owner"})
                else:
                    skipped_users.append({"user_id": user_id, "reason": "User already in team"})
                continue
            
            # Add user to team
            user_tenant = {
                "id": get_uuid(),
                "tenant_id": team_id,
                "user_id": user_id,
                "invited_by": current_user.id,
                "role": UserTenantRole.NORMAL,
                "status": StatusEnum.VALID.value,
            }
            UserTenantService.save(**user_tenant)
            added_users.append(user_id)
        
        return get_json_result(
            data={
                "added_users": added_users,
                "skipped_users": skipped_users
            },
            message=f"Added {len(added_users)} user(s) to team"
        )
    except Exception as e:
        return server_error_response(e)


@manager.route("/<team_id>/users", methods=["DELETE"])  # noqa: F821
@login_required
def remove_team_members(team_id):
    """Remove users from a team by setting status=0."""
    try:
        req = request.json
        if not req or 'user_ids' not in req:
            return get_data_error_result(message="user_ids array is required")
        
        user_ids = req['user_ids']
        if not isinstance(user_ids, list) or not user_ids:
            return get_data_error_result(message="user_ids must be a non-empty array")
        
        # Verify team exists
        success, tenant = TenantService.get_by_id(team_id)
        if not success:
            return get_data_error_result(message="Team not found.")
        
        # Verify current user is the owner of the team
        user_tenant = UserTenantService.filter_by_tenant_and_user_id(team_id, current_user.id)
        if not user_tenant or user_tenant.role != UserTenantRole.OWNER:
            return get_json_result(
                data=False,
                message='No authorization. Only team owner can remove members.',
                code=RetCode.AUTHENTICATION_ERROR)
        
        removed_users = []
        skipped_users = []
        
        for user_id in user_ids:
            # Check if user is in the team
            user_tenant = UserTenantService.filter_by_tenant_and_user_id(team_id, user_id)
            if not user_tenant:
                skipped_users.append({"user_id": user_id, "reason": "User not in team"})
                continue
            
            # Don't allow removing the owner
            if user_tenant.role == UserTenantRole.OWNER:
                skipped_users.append({"user_id": user_id, "reason": "Cannot remove team owner"})
                continue
            
            # Soft delete by setting status=0
            UserTenantService.filter_update(
                [
                    UserTenant.tenant_id == team_id,
                    UserTenant.user_id == user_id
                ],
                {"status": StatusEnum.INVALID.value}
            )
            removed_users.append(user_id)
        
        return get_json_result(
            data={
                "removed_users": removed_users,
                "skipped_users": skipped_users
            },
            message=f"Removed {len(removed_users)} user(s) from team"
        )
    except Exception as e:
        return server_error_response(e)
