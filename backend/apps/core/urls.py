from django.urls import path
from . import manage_views as m, pwa, views

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("manifest.webmanifest", pwa.manifest, name="manifest"),
    path("sw.js", pwa.service_worker, name="service_worker"),
    path("offline/", pwa.offline, name="offline"),
    path("healthz", pwa.healthz, name="healthz"),
    path("settings/", m.settings_page, name="settings"),
    path("halls/", m.hall_list, name="hall_list"),
    path("halls/new/", m.hall_create, name="hall_new"),
    path("halls/<int:pk>/edit/", m.hall_edit, name="hall_edit"),
    path("users/", m.user_list, name="user_list"),
    path("users/new/", m.user_create, name="user_new"),
    path("users/<int:pk>/edit/", m.user_edit, name="user_edit"),
    path("backup/", m.backup_page, name="backup"),
    path("backup/download/", m.backup_download, name="backup_download"),
    path("backup/restore/", m.backup_restore, name="backup_restore"),
    path("notifications/", m.notifications_page, name="notifications"),
    path("notifications/count/", m.notifications_count, name="notifications_count"),
]
