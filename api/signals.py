from django.db.models.signals import post_save
from django.dispatch import receiver
from .models import AuditLog, Document


@receiver(post_save, sender=Document)
def write_document_audit_log(sender, instance, **kwargs):
    """Audit Document creates/updates. The view/serializer saves inside transaction.atomic()."""
    was_adding = getattr(instance, '_was_adding', False)
    action = AuditLog.Action.CREATED if was_adding else AuditLog.Action.UPDATED
    actor = instance.created_by if was_adding else (instance.last_modified_by or instance.created_by)
    AuditLog.objects.create(
        actor=actor,
        action=action,
        model_name='Document',
        object_id=str(instance.id),
        metadata={
            'workspace_id': str(instance.workspace_id),
            'title': instance.title,
            'status': instance.status,
        },
    )
