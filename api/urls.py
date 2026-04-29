from django.urls import include, path
from rest_framework.routers import DefaultRouter
from .views import (
    AuditLogViewSet,
    CommentViewSet,
    DocumentViewSet,
    InvitationViewSet,
    TagViewSet,
    UserViewSet,
    WorkspaceViewSet,
    health_check,
    login,
    register,
)

router = DefaultRouter()
router.register(r'users', UserViewSet, basename='users')
router.register(r'workspaces', WorkspaceViewSet, basename='workspaces')
router.register(r'documents', DocumentViewSet, basename='documents')
router.register(r'comments', CommentViewSet, basename='comments')
router.register(r'tags', TagViewSet, basename='tags')
router.register(r'invitations', InvitationViewSet, basename='invitations')
router.register(r'audit-logs', AuditLogViewSet, basename='audit-logs')

urlpatterns = [
    path('health/', health_check, name='health-check'),
    path('auth/register/', register, name='register'),
    path('auth/login/', login, name='login'),
    path('', include(router.urls)),
]
