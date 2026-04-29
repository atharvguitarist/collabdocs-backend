from django.contrib.auth import authenticate
from django.contrib.auth.models import User
from django.db import IntegrityError, transaction
from rest_framework import serializers
from rest_framework_simplejwt.tokens import RefreshToken
from .models import AuditLog, Comment, Document, DocumentVersion, Invitation, Tag, Workspace, WorkspaceMember


def token_payload(user):
    refresh = RefreshToken.for_user(user)
    return {'refresh': str(refresh), 'access': str(refresh.access_token)}


class UserSerializer(serializers.ModelSerializer):
    full_name = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ['id', 'username', 'email', 'first_name', 'last_name', 'full_name']

    def get_full_name(self, obj):
        return obj.get_full_name() or obj.username


class RegisterSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150)
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, min_length=8)
    first_name = serializers.CharField(required=False, allow_blank=True)
    last_name = serializers.CharField(required=False, allow_blank=True)

    def validate_username(self, value):
        if User.objects.filter(username=value).exists():
            raise serializers.ValidationError('Username already exists.')
        return value

    def create(self, validated_data):
        return User.objects.create_user(**validated_data)


class LoginSerializer(serializers.Serializer):
    username = serializers.CharField()
    password = serializers.CharField(write_only=True)

    def validate(self, attrs):
        user = authenticate(username=attrs.get('username'), password=attrs.get('password'))
        if not user:
            raise serializers.ValidationError({'detail': 'Invalid username or password.'})
        attrs['user'] = user
        return attrs


class WorkspaceMemberSerializer(serializers.ModelSerializer):
    user = UserSerializer(read_only=True)
    user_id = serializers.IntegerField(write_only=True)
    invited_by = UserSerializer(read_only=True)

    class Meta:
        model = WorkspaceMember
        fields = ['id', 'workspace', 'user', 'user_id', 'role', 'invited_by', 'created_at']
        read_only_fields = ['id', 'workspace', 'user', 'invited_by', 'created_at']

    def validate_role(self, value):
        if value not in WorkspaceMember.Role.values:
            raise serializers.ValidationError('Invalid workspace role.')
        return value


class WorkspaceSerializer(serializers.ModelSerializer):
    owner = UserSerializer(read_only=True)
    member_count = serializers.SerializerMethodField()
    document_count = serializers.SerializerMethodField()

    class Meta:
        model = Workspace
        fields = ['id', 'name', 'description', 'owner', 'is_active', 'member_count', 'document_count', 'created_at', 'updated_at']
        read_only_fields = ['id', 'owner', 'member_count', 'document_count', 'created_at', 'updated_at']

    def validate_name(self, value):
        if len(value.strip()) < 3:
            raise serializers.ValidationError('Workspace name must be at least 3 characters long.')
        return value.strip()

    def get_member_count(self, obj):
        return getattr(obj, 'member_count_value', None) if hasattr(obj, 'member_count_value') else obj.members.count()

    def get_document_count(self, obj):
        return getattr(obj, 'document_count_value', None) if hasattr(obj, 'document_count_value') else obj.documents.count()

    def create(self, validated_data):
        request = self.context['request']
        with transaction.atomic():
            workspace = Workspace.objects.create(owner=request.user, **validated_data)
            WorkspaceMember.objects.create(
                workspace=workspace,
                user=request.user,
                role=WorkspaceMember.Role.ADMIN,
                invited_by=request.user,
            )
            AuditLog.objects.create(
                actor=request.user,
                action=AuditLog.Action.CREATED,
                model_name='Workspace',
                object_id=str(workspace.id),
                metadata={'name': workspace.name},
            )
        return workspace


class TagSerializer(serializers.ModelSerializer):
    document_count = serializers.SerializerMethodField()

    class Meta:
        model = Tag
        fields = ['id', 'name', 'color', 'document_count', 'created_at']
        read_only_fields = ['id', 'document_count', 'created_at']

    def validate_name(self, value):
        value = value.strip().lower()
        if len(value) < 2:
            raise serializers.ValidationError('Tag name must be at least 2 characters long.')
        return value

    def get_document_count(self, obj):
        return getattr(obj, 'document_count_value', None) if hasattr(obj, 'document_count_value') else obj.documents.count()


class DocumentVersionSerializer(serializers.ModelSerializer):
    created_by = UserSerializer(read_only=True)

    class Meta:
        model = DocumentVersion
        fields = ['id', 'document', 'version_number', 'title_snapshot', 'content_snapshot', 'status_snapshot', 'created_by', 'created_at']
        read_only_fields = fields


class DocumentSerializer(serializers.ModelSerializer):
    created_by = UserSerializer(read_only=True)
    last_modified_by = UserSerializer(read_only=True)
    tags = TagSerializer(many=True, read_only=True)
    tag_ids = serializers.ListField(child=serializers.UUIDField(), write_only=True, required=False)
    comment_count = serializers.SerializerMethodField()
    latest_version = serializers.SerializerMethodField()

    class Meta:
        model = Document
        fields = [
            'id', 'workspace', 'title', 'content', 'status', 'created_by', 'last_modified_by',
            'tags', 'tag_ids', 'comment_count', 'latest_version', 'created_at', 'updated_at'
        ]
        read_only_fields = ['id', 'created_by', 'last_modified_by', 'tags', 'comment_count', 'latest_version', 'created_at', 'updated_at']

    def validate(self, attrs):
        title = attrs.get('title', getattr(self.instance, 'title', ''))
        content = attrs.get('content', getattr(self.instance, 'content', ''))
        if title and len(title.strip()) < 3:
            raise serializers.ValidationError({'title': 'Document title must be at least 3 characters long.'})
        if content is not None and len(content.strip()) == 0:
            raise serializers.ValidationError({'content': 'Document content cannot be blank.'})
        return attrs

    def get_comment_count(self, obj):
        return getattr(obj, 'comment_count_value', None) if hasattr(obj, 'comment_count_value') else obj.comments.count()

    def get_latest_version(self, obj):
        latest = obj.versions.order_by('-version_number').first()
        return latest.version_number if latest else 0

    def _set_tags(self, document, tag_ids):
        if tag_ids is not None:
            tags = list(Tag.objects.filter(id__in=tag_ids))
            if len(tags) != len(set(tag_ids)):
                raise serializers.ValidationError({'tag_ids': 'One or more tags do not exist.'})
            document.tags.set(tags)

    def _create_version(self, document, user):
        version_number = document.versions.count() + 1
        DocumentVersion.objects.create(
            document=document,
            version_number=version_number,
            title_snapshot=document.title,
            content_snapshot=document.content,
            status_snapshot=document.status,
            created_by=user,
        )

    def create(self, validated_data):
        request = self.context['request']
        tag_ids = validated_data.pop('tag_ids', None)
        with transaction.atomic():
            document = Document.objects.create(created_by=request.user, last_modified_by=request.user, **validated_data)
            self._set_tags(document, tag_ids)
            self._create_version(document, request.user)
        return document

    def update(self, instance, validated_data):
        request = self.context['request']
        tag_ids = validated_data.pop('tag_ids', None)
        with transaction.atomic():
            for attr, value in validated_data.items():
                setattr(instance, attr, value)
            instance.last_modified_by = request.user
            instance.save()
            self._set_tags(instance, tag_ids)
            self._create_version(instance, request.user)
        return instance


class CommentSerializer(serializers.ModelSerializer):
    user = UserSerializer(read_only=True)
    replies_count = serializers.SerializerMethodField()

    class Meta:
        model = Comment
        fields = ['id', 'document', 'user', 'body', 'parent', 'is_resolved', 'replies_count', 'created_at', 'updated_at']
        read_only_fields = ['id', 'user', 'replies_count', 'created_at', 'updated_at']

    def validate(self, attrs):
        parent = attrs.get('parent')
        document = attrs.get('document') or getattr(self.instance, 'document', None)
        if parent and parent.document_id != document.id:
            raise serializers.ValidationError({'parent': 'Reply parent must belong to the same document.'})
        body = attrs.get('body', getattr(self.instance, 'body', ''))
        if len(body.strip()) < 2:
            raise serializers.ValidationError({'body': 'Comment body must be at least 2 characters long.'})
        return attrs

    def get_replies_count(self, obj):
        return getattr(obj, 'replies_count_value', None) if hasattr(obj, 'replies_count_value') else obj.replies.count()


class InvitationSerializer(serializers.ModelSerializer):
    invited_by = UserSerializer(read_only=True)

    class Meta:
        model = Invitation
        fields = ['id', 'workspace', 'email', 'role', 'status', 'invited_by', 'created_at', 'updated_at']
        read_only_fields = ['id', 'status', 'invited_by', 'created_at', 'updated_at']

    def validate_role(self, value):
        if value == WorkspaceMember.Role.ADMIN:
            raise serializers.ValidationError('Invitations cannot grant admin role directly. Add as viewer/editor first, then promote intentionally.')
        return value


class AuditLogSerializer(serializers.ModelSerializer):
    actor = UserSerializer(read_only=True)

    class Meta:
        model = AuditLog
        fields = ['id', 'actor', 'action', 'model_name', 'object_id', 'metadata', 'created_at']
        read_only_fields = fields
