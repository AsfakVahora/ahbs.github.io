from django.contrib.sessions.models import Session
from django.db.models import F
from apps.accounts.models import User
from .models import AdminAudit

def audit(actor, action, subject, details=''):
    return AdminAudit.objects.create(actor=actor,action=action,subject=str(subject)[:180],details=details)

def invalidate_sessions(user):
    User.objects.filter(pk=user.pk).update(access_version=F('access_version')+1)
    for session in Session.objects.iterator():
        if str(session.get_decoded().get('_auth_user_id'))==str(user.pk):session.delete()
