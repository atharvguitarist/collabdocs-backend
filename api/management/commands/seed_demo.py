from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.db import transaction
from api.models import Document, DocumentVersion, Tag, Workspace, WorkspaceMember


class Command(BaseCommand):
    help = 'Seed demo users, one workspace, tags, and documents for Postman/demo.'

    def handle(self, *args, **options):
        with transaction.atomic():
            admin, _ = User.objects.get_or_create(username='admin', defaults={'email': 'admin@example.com', 'first_name': 'Collab', 'last_name': 'Admin'})
            if not admin.has_usable_password():
                admin.set_password('admin12345')
                admin.save()
            editor, _ = User.objects.get_or_create(username='editor', defaults={'email': 'editor@example.com', 'first_name': 'Eddy', 'last_name': 'Editor'})
            if not editor.has_usable_password():
                editor.set_password('editor12345')
                editor.save()
            viewer, _ = User.objects.get_or_create(username='viewer', defaults={'email': 'viewer@example.com', 'first_name': 'Vi', 'last_name': 'Viewer'})
            if not viewer.has_usable_password():
                viewer.set_password('viewer12345')
                viewer.save()

            workspace, _ = Workspace.objects.get_or_create(
                name='Engineering Knowledge Base',
                defaults={'description': 'Demo workspace for CollabDocs evaluation.', 'owner': admin},
            )
            WorkspaceMember.objects.get_or_create(workspace=workspace, user=admin, defaults={'role': WorkspaceMember.Role.ADMIN, 'invited_by': admin})
            WorkspaceMember.objects.get_or_create(workspace=workspace, user=editor, defaults={'role': WorkspaceMember.Role.EDITOR, 'invited_by': admin})
            WorkspaceMember.objects.get_or_create(workspace=workspace, user=viewer, defaults={'role': WorkspaceMember.Role.VIEWER, 'invited_by': admin})

            tag_names = ['python', 'api', 'database', 'django', 'planning']
            tags = []
            for name in tag_names:
                tag, _ = Tag.objects.get_or_create(name=name)
                tags.append(tag)

            if not Document.objects.filter(workspace=workspace, title='Django API Style Guide').exists():
                doc = Document.objects.create(
                    workspace=workspace,
                    title='Django API Style Guide',
                    content='Use serializers for validation, ModelViewSet for CRUD, select_related for nested data, and transactions for critical writes.',
                    status=Document.Status.PUBLISHED,
                    created_by=admin,
                    last_modified_by=admin,
                )
                doc.tags.add(tags[0], tags[1], tags[3])
                DocumentVersion.objects.get_or_create(document=doc, version_number=1, defaults={'title_snapshot': doc.title, 'content_snapshot': doc.content, 'status_snapshot': doc.status, 'created_by': admin})
            if not Document.objects.filter(workspace=workspace, title='Database Transaction Notes').exists():
                doc = Document.objects.create(
                    workspace=workspace,
                    title='Database Transaction Notes',
                    content='Use transaction.atomic() for workspace creation, membership changes, document versioning, and audit logging.',
                    status=Document.Status.REVIEW,
                    created_by=editor,
                    last_modified_by=editor,
                )
                doc.tags.add(tags[2], tags[3])
                DocumentVersion.objects.get_or_create(document=doc, version_number=1, defaults={'title_snapshot': doc.title, 'content_snapshot': doc.content, 'status_snapshot': doc.status, 'created_by': editor})

        self.stdout.write(self.style.SUCCESS('Seed complete. Users: admin/admin12345, editor/editor12345, viewer/viewer12345'))
