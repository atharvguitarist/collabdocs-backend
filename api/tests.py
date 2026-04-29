from django.contrib.auth.models import User
from rest_framework.test import APITestCase
from rest_framework import status
from api.models import AuditLog, Document, DocumentVersion, Tag, Workspace, WorkspaceMember


class CollabDocsFlowTests(APITestCase):
    def setUp(self):
        self.admin = User.objects.create_user(username='admin', password='admin12345', email='admin@example.com')
        self.editor = User.objects.create_user(username='editor', password='editor12345', email='editor@example.com')
        self.viewer = User.objects.create_user(username='viewer', password='viewer12345', email='viewer@example.com')
        response = self.client.post('/api/auth/login/', {'username': 'admin', 'password': 'admin12345'}, format='json')
        self.admin_token = response.data['access']
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {self.admin_token}')

    def test_workspace_create_adds_owner_as_admin(self):
        res = self.client.post('/api/workspaces/', {'name': 'Project Alpha', 'description': 'Demo'}, format='json')
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        workspace = Workspace.objects.get(id=res.data['id'])
        self.assertTrue(WorkspaceMember.objects.filter(workspace=workspace, user=self.admin, role='admin').exists())

    def test_duplicate_member_returns_conflict(self):
        workspace = Workspace.objects.create(name='Project Alpha', owner=self.admin)
        WorkspaceMember.objects.create(workspace=workspace, user=self.admin, role='admin')
        WorkspaceMember.objects.create(workspace=workspace, user=self.editor, role='editor')
        res = self.client.post(f'/api/workspaces/{workspace.id}/add-member/', {'user_id': self.editor.id, 'role': 'viewer'}, format='json')
        self.assertEqual(res.status_code, status.HTTP_409_CONFLICT)

    def test_document_create_makes_version_and_audit_log(self):
        workspace = Workspace.objects.create(name='Project Alpha', owner=self.admin)
        WorkspaceMember.objects.create(workspace=workspace, user=self.admin, role='admin')
        tag = Tag.objects.create(name='django')
        res = self.client.post('/api/documents/', {
            'workspace': str(workspace.id),
            'title': 'Versioned Doc',
            'content': 'Initial content',
            'status': 'draft',
            'tag_ids': [str(tag.id)],
        }, format='json')
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        doc = Document.objects.get(id=res.data['id'])
        self.assertEqual(DocumentVersion.objects.filter(document=doc).count(), 1)
        self.assertTrue(AuditLog.objects.filter(model_name='Document', object_id=str(doc.id), action='created').exists())

    def test_invalid_tag_rolls_back_document_create(self):
        workspace = Workspace.objects.create(name='Project Alpha', owner=self.admin)
        WorkspaceMember.objects.create(workspace=workspace, user=self.admin, role='admin')
        before = Document.objects.count()
        res = self.client.post('/api/documents/', {
            'workspace': str(workspace.id),
            'title': 'Rollback Doc',
            'content': 'This should not stay if tag fails.',
            'tag_ids': ['11111111-1111-1111-1111-111111111111'],
        }, format='json')
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(Document.objects.count(), before)
