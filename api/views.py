from django.contrib.auth.models import User
from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action, api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework_simplejwt.tokens import RefreshToken
from .models import AuditLog, Comment, Document, Invitation, Tag, Workspace, WorkspaceMember
from .permissions import can_admin, can_edit, can_read
from .serializers import (
    AuditLogSerializer,
    CommentSerializer,
    DocumentSerializer,
    DocumentVersionSerializer,
    InvitationSerializer,
    LoginSerializer,
    RegisterSerializer,
    TagSerializer,
    UserSerializer,
    WorkspaceMemberSerializer,
    WorkspaceSerializer,
    token_payload,
)


@api_view(['GET'])
@authentication_classes([])
@permission_classes([])
def health_check(request):
    return Response({'status': 'ok', 'service': 'CollabDocs API'})


@api_view(['POST'])
@authentication_classes([])
@permission_classes([AllowAny])
def register(request):
    serializer = RegisterSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    user = serializer.save()
    tokens = token_payload(user)
    return Response({
        'user': UserSerializer(user).data,
        'access': tokens['access'],
        'refresh': tokens['refresh'],
    }, status=status.HTTP_201_CREATED)


@api_view(['POST'])
@authentication_classes([])
@permission_classes([AllowAny])
def login(request):
    serializer = LoginSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    user = serializer.validated_data['user']
    tokens = token_payload(user)
    return Response({
        'user': UserSerializer(user).data,
        'access': tokens['access'],
        'refresh': tokens['refresh'],
    })


class UserViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = UserSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        qs = User.objects.all().order_by('username')
        q = self.request.query_params.get('q')
        user_ids = self.request.query_params.get('ids')
        created_after = self.request.query_params.get('created_after')
        created_before = self.request.query_params.get('created_before')
        if q:
            qs = qs.filter(Q(username__icontains=q) | Q(email__icontains=q) | Q(first_name__icontains=q) | Q(last_name__icontains=q))
        if user_ids:
            qs = qs.filter(id__in=[x for x in user_ids.split(',') if x.strip().isdigit()])
        if created_after:
            qs = qs.filter(date_joined__gte=created_after)
        if created_before:
            qs = qs.filter(date_joined__lte=created_before)
        return qs

    @action(detail=False, methods=['get'])
    def me(self, request):
        return Response(UserSerializer(request.user).data)


class WorkspaceViewSet(viewsets.ModelViewSet):
    serializer_class = WorkspaceSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        workspace_ids = WorkspaceMember.objects.filter(user=self.request.user).values_list('workspace_id', flat=True)
        qs = Workspace.objects.filter(id__in=workspace_ids).select_related('owner').annotate(
            member_count_value=Count('members', distinct=True),
            document_count_value=Count('documents', distinct=True),
        ).order_by('-created_at')
        q = self.request.query_params.get('q')
        active = self.request.query_params.get('is_active')
        ids = self.request.query_params.get('ids')
        created_after = self.request.query_params.get('created_after')
        created_before = self.request.query_params.get('created_before')
        if q:
            qs = qs.filter(Q(name__icontains=q) | Q(description__icontains=q))
        if active in {'true', 'false'}:
            qs = qs.filter(is_active=(active == 'true'))
        if ids:
            qs = qs.filter(id__in=[x.strip() for x in ids.split(',') if x.strip()])
        if created_after:
            qs = qs.filter(created_at__gte=created_after)
        if created_before:
            qs = qs.filter(created_at__lte=created_before)
        return qs

    def update(self, request, *args, **kwargs):
        workspace = self.get_object()
        if not can_admin(request.user, workspace):
            return Response({'detail': 'Only workspace admins can update this workspace.'}, status=status.HTTP_403_FORBIDDEN)
        return super().update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        workspace = self.get_object()
        if not can_admin(request.user, workspace):
            return Response({'detail': 'Only workspace admins can delete this workspace.'}, status=status.HTTP_403_FORBIDDEN)
        return super().destroy(request, *args, **kwargs)

    @action(detail=True, methods=['get'])
    def members(self, request, pk=None):
        workspace = self.get_object()
        if not can_read(request.user, workspace):
            return Response({'detail': 'You are not a member of this workspace.'}, status=status.HTTP_403_FORBIDDEN)
        members = workspace.members.select_related('user', 'workspace', 'invited_by').order_by('user__username')
        role = request.query_params.get('role')
        if role:
            members = members.filter(role__in=[r.strip() for r in role.split(',')])
        return Response(WorkspaceMemberSerializer(members, many=True).data)

    @action(detail=True, methods=['post'], url_path='add-member')
    def add_member(self, request, pk=None):
        workspace = self.get_object()
        if not can_admin(request.user, workspace):
            return Response({'detail': 'Only workspace admins can add members.'}, status=status.HTTP_403_FORBIDDEN)
        serializer = WorkspaceMemberSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            with transaction.atomic():
                user = User.objects.get(id=serializer.validated_data['user_id'])
                member = WorkspaceMember.objects.create(
                    workspace=workspace,
                    user=user,
                    role=serializer.validated_data['role'],
                    invited_by=request.user,
                )
                AuditLog.objects.create(
                    actor=request.user,
                    action=AuditLog.Action.MEMBER_ADDED,
                    model_name='WorkspaceMember',
                    object_id=str(member.id),
                    metadata={'workspace_id': str(workspace.id), 'user_id': user.id, 'role': member.role},
                )
        except User.DoesNotExist:
            return Response({'detail': 'User does not exist.'}, status=status.HTTP_404_NOT_FOUND)
        except IntegrityError:
            return Response({'detail': 'This user is already a member of the workspace.'}, status=status.HTTP_409_CONFLICT)
        return Response(WorkspaceMemberSerializer(member).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'])
    def invite(self, request, pk=None):
        workspace = self.get_object()
        if not can_admin(request.user, workspace):
            return Response({'detail': 'Only workspace admins can invite collaborators.'}, status=status.HTTP_403_FORBIDDEN)
        serializer = InvitationSerializer(data={**request.data, 'workspace': str(workspace.id)})
        serializer.is_valid(raise_exception=True)
        try:
            with transaction.atomic():
                invitation = serializer.save(invited_by=request.user)
                AuditLog.objects.create(
                    actor=request.user,
                    action=AuditLog.Action.INVITED,
                    model_name='Invitation',
                    object_id=str(invitation.id),
                    metadata={'workspace_id': str(workspace.id), 'email': invitation.email, 'role': invitation.role},
                )
        except IntegrityError:
            return Response({'detail': 'A pending invitation already exists for this email in this workspace.'}, status=status.HTTP_409_CONFLICT)
        return Response(InvitationSerializer(invitation).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['get'])
    def stats(self, request, pk=None):
        workspace = self.get_object()
        if not can_read(request.user, workspace):
            return Response({'detail': 'You are not a member of this workspace.'}, status=status.HTTP_403_FORBIDDEN)
        role_counts = list(workspace.members.values('role').annotate(count=Count('id')).order_by('role'))
        status_counts = list(workspace.documents.values('status').annotate(count=Count('id')).order_by('status'))
        return Response({
            'workspace_id': str(workspace.id),
            'members_total': workspace.members.count(),
            'documents_total': workspace.documents.count(),
            'comments_total': Comment.objects.filter(document__workspace=workspace).count(),
            'role_counts': role_counts,
            'document_status_counts': status_counts,
        })


class DocumentViewSet(viewsets.ModelViewSet):
    serializer_class = DocumentSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        workspace_ids = WorkspaceMember.objects.filter(user=self.request.user).values_list('workspace_id', flat=True)
        qs = Document.objects.filter(workspace_id__in=workspace_ids).select_related(
            'workspace', 'created_by', 'last_modified_by'
        ).prefetch_related('tags').annotate(comment_count_value=Count('comments', distinct=True)).order_by('-updated_at')
        q = self.request.query_params.get('q')
        workspace = self.request.query_params.get('workspace')
        status_param = self.request.query_params.get('status')
        tag = self.request.query_params.get('tag')
        ids = self.request.query_params.get('ids')
        created_after = self.request.query_params.get('created_after')
        created_before = self.request.query_params.get('created_before')
        if q:
            qs = qs.filter(Q(title__icontains=q) | Q(content__icontains=q))
        if workspace:
            qs = qs.filter(workspace_id=workspace)
        if status_param:
            qs = qs.filter(status__in=[s.strip() for s in status_param.split(',')])
        if tag:
            qs = qs.filter(tags__name__icontains=tag)
        if ids:
            qs = qs.filter(id__in=[x.strip() for x in ids.split(',') if x.strip()])
        if created_after:
            qs = qs.filter(created_at__gte=created_after)
        if created_before:
            qs = qs.filter(created_at__lte=created_before)
        return qs.distinct()

    def perform_create(self, serializer):
        workspace = serializer.validated_data['workspace']
        if not can_edit(self.request.user, workspace):
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied('Only workspace admins and editors can create documents.')
        serializer.save()

    def update(self, request, *args, **kwargs):
        document = self.get_object()
        if not can_edit(request.user, document.workspace):
            return Response({'detail': 'Only workspace admins and editors can update documents.'}, status=status.HTTP_403_FORBIDDEN)
        return super().update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        document = self.get_object()
        if not can_edit(request.user, document.workspace):
            return Response({'detail': 'Only workspace admins and editors can delete documents.'}, status=status.HTTP_403_FORBIDDEN)
        with transaction.atomic():
            AuditLog.objects.create(
                actor=request.user,
                action=AuditLog.Action.DELETED,
                model_name='Document',
                object_id=str(document.id),
                metadata={'workspace_id': str(document.workspace_id), 'title': document.title},
            )
            return super().destroy(request, *args, **kwargs)

    @action(detail=True, methods=['get'])
    def versions(self, request, pk=None):
        document = self.get_object()
        versions = document.versions.select_related('created_by', 'document').order_by('-version_number')
        return Response(DocumentVersionSerializer(versions, many=True).data)

    @action(detail=True, methods=['post'], url_path='add-tag')
    def add_tag(self, request, pk=None):
        document = self.get_object()
        if not can_edit(request.user, document.workspace):
            return Response({'detail': 'Only workspace admins and editors can tag documents.'}, status=status.HTTP_403_FORBIDDEN)
        tag_id = request.data.get('tag_id')
        if not tag_id:
            return Response({'detail': 'tag_id is required.'}, status=status.HTTP_400_BAD_REQUEST)
        try:
            tag = Tag.objects.get(id=tag_id)
        except Tag.DoesNotExist:
            return Response({'detail': 'Tag does not exist.'}, status=status.HTTP_404_NOT_FOUND)
        document.tags.add(tag)
        return Response({'detail': 'Tag added to document.', 'document_id': str(document.id), 'tag_id': str(tag.id)})

    @action(detail=False, methods=['get'])
    def summary(self, request):
        workspace_ids = WorkspaceMember.objects.filter(user=request.user).values_list('workspace_id', flat=True)
        status_counts = list(Document.objects.filter(workspace_id__in=workspace_ids).values('status').annotate(count=Count('id')).order_by('status'))
        top_tags = list(Tag.objects.filter(documents__workspace_id__in=workspace_ids).values('name').annotate(count=Count('documents')).order_by('-count')[:5])
        return Response({
            'total_documents': Document.objects.filter(workspace_id__in=workspace_ids).count(),
            'status_counts': status_counts,
            'top_tags': top_tags,
        })


class CommentViewSet(viewsets.ModelViewSet):
    serializer_class = CommentSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        workspace_ids = WorkspaceMember.objects.filter(user=self.request.user).values_list('workspace_id', flat=True)
        qs = Comment.objects.filter(document__workspace_id__in=workspace_ids).select_related(
            'document', 'document__workspace', 'user', 'parent'
        ).annotate(replies_count_value=Count('replies', distinct=True)).order_by('-created_at')
        document = self.request.query_params.get('document')
        resolved = self.request.query_params.get('is_resolved')
        body = self.request.query_params.get('body')
        ids = self.request.query_params.get('ids')
        created_after = self.request.query_params.get('created_after')
        created_before = self.request.query_params.get('created_before')
        if document:
            qs = qs.filter(document_id=document)
        if resolved in {'true', 'false'}:
            qs = qs.filter(is_resolved=(resolved == 'true'))
        if body:
            qs = qs.filter(body__icontains=body)
        if ids:
            qs = qs.filter(id__in=[x.strip() for x in ids.split(',') if x.strip()])
        if created_after:
            qs = qs.filter(created_at__gte=created_after)
        if created_before:
            qs = qs.filter(created_at__lte=created_before)
        return qs

    def perform_create(self, serializer):
        document = serializer.validated_data['document']
        if not can_read(self.request.user, document.workspace):
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied('Only workspace members can comment on documents.')
        with transaction.atomic():
            comment = serializer.save(user=self.request.user)
            AuditLog.objects.create(
                actor=self.request.user,
                action=AuditLog.Action.CREATED,
                model_name='Comment',
                object_id=str(comment.id),
                metadata={'document_id': str(document.id)},
            )

    @action(detail=True, methods=['get'])
    def replies(self, request, pk=None):
        comment = self.get_object()
        replies = comment.replies.select_related('user', 'document').order_by('created_at')
        return Response(CommentSerializer(replies, many=True).data)

    @action(detail=True, methods=['post'])
    def resolve(self, request, pk=None):
        comment = self.get_object()
        if not can_edit(request.user, comment.document.workspace) and comment.user_id != request.user.id:
            return Response({'detail': 'Only editors/admins or the comment author can resolve this comment.'}, status=status.HTTP_403_FORBIDDEN)
        comment.is_resolved = True
        comment.save(update_fields=['is_resolved', 'updated_at'])
        return Response(CommentSerializer(comment).data)


class TagViewSet(viewsets.ModelViewSet):
    serializer_class = TagSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        qs = Tag.objects.annotate(document_count_value=Count('documents', distinct=True)).order_by('name')
        q = self.request.query_params.get('q')
        ids = self.request.query_params.get('ids')
        created_after = self.request.query_params.get('created_after')
        created_before = self.request.query_params.get('created_before')
        if q:
            qs = qs.filter(name__icontains=q)
        if ids:
            qs = qs.filter(id__in=[x.strip() for x in ids.split(',') if x.strip()])
        if created_after:
            qs = qs.filter(created_at__gte=created_after)
        if created_before:
            qs = qs.filter(created_at__lte=created_before)
        return qs

    @action(detail=False, methods=['get'])
    def stats(self, request):
        return Response({
            'total_tags': Tag.objects.count(),
            'top_tags': list(Tag.objects.values('name').annotate(count=Count('documents')).order_by('-count')[:10]),
        })


class InvitationViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = InvitationSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        workspace_ids = WorkspaceMember.objects.filter(user=self.request.user).values_list('workspace_id', flat=True)
        qs = Invitation.objects.filter(workspace_id__in=workspace_ids).select_related('workspace', 'invited_by').order_by('-created_at')
        email = self.request.query_params.get('email')
        status_param = self.request.query_params.get('status')
        if email:
            qs = qs.filter(email__icontains=email)
        if status_param:
            qs = qs.filter(status__in=[s.strip() for s in status_param.split(',')])
        return qs


class AuditLogViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = AuditLogSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        workspace_ids = WorkspaceMember.objects.filter(user=self.request.user).values_list('workspace_id', flat=True)
        document_ids = Document.objects.filter(workspace_id__in=workspace_ids).values_list('id', flat=True)
        qs = AuditLog.objects.filter(
            Q(model_name='Workspace', object_id__in=[str(x) for x in workspace_ids]) |
            Q(model_name='Document', object_id__in=[str(x) for x in document_ids]) |
            Q(metadata__workspace_id__in=[str(x) for x in workspace_ids])
        ).select_related('actor').order_by('-created_at')
        action = self.request.query_params.get('action')
        model_name = self.request.query_params.get('model_name')
        created_after = self.request.query_params.get('created_after')
        created_before = self.request.query_params.get('created_before')
        if action:
            qs = qs.filter(action__in=[a.strip() for a in action.split(',')])
        if model_name:
            qs = qs.filter(model_name__icontains=model_name)
        if created_after:
            qs = qs.filter(created_at__gte=created_after)
        if created_before:
            qs = qs.filter(created_at__lte=created_before)
        return qs

    @action(detail=False, methods=['get'])
    def summary(self, request):
        qs = self.get_queryset()
        return Response({
            'total_logs': qs.count(),
            'by_action': list(qs.values('action').annotate(count=Count('id')).order_by('-count')),
            'by_model': list(qs.values('model_name').annotate(count=Count('id')).order_by('-count')),
        })
