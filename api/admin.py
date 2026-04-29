from django.contrib import admin
from .models import AuditLog, Comment, Document, DocumentVersion, Invitation, Tag, Workspace, WorkspaceMember

admin.site.register(Workspace)
admin.site.register(WorkspaceMember)
admin.site.register(Invitation)
admin.site.register(Document)
admin.site.register(DocumentVersion)
admin.site.register(Comment)
admin.site.register(Tag)
admin.site.register(AuditLog)
