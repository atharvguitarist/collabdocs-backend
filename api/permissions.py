from rest_framework.permissions import BasePermission, SAFE_METHODS
from .models import WorkspaceMember


class IsWorkspaceMember(BasePermission):
    message = 'You must be a member of this workspace.'

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated)


class IsWorkspaceAdmin(BasePermission):
    message = 'Only workspace admins can perform this action.'

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated)


def get_user_role(user, workspace):
    if not user or not user.is_authenticated or not workspace:
        return None
    membership = WorkspaceMember.objects.filter(workspace=workspace, user=user).only('role').first()
    return membership.role if membership else None


def can_read(user, workspace):
    return get_user_role(user, workspace) in {WorkspaceMember.Role.ADMIN, WorkspaceMember.Role.EDITOR, WorkspaceMember.Role.VIEWER}


def can_edit(user, workspace):
    return get_user_role(user, workspace) in {WorkspaceMember.Role.ADMIN, WorkspaceMember.Role.EDITOR}


def can_admin(user, workspace):
    return get_user_role(user, workspace) == WorkspaceMember.Role.ADMIN
