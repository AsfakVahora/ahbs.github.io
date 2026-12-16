from django.urls import path
from . import views
urlpatterns=[
 path('insights/',views.insights,name='insights'),path('workspace/metrics/',views.metrics_data,name='metrics_data'),
 path('social/',views.social,name='social'),path('social/new/',views.social_editor,name='social_create'),
 path('social/<int:pk>/edit/',views.social_editor,name='social_edit'),path('social/<int:pk>/action/',views.social_action,name='social_action'),
 path('social/connections/',views.connections,name='social_connections'),path('team/',views.team,name='team'),
 path('team/<int:pk>/action/',views.team_action,name='team_action'),path('audit/',views.audit_log,name='audit_log'),
]
