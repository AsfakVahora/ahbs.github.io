from django.contrib import admin
from .models import BusinessProfile, Notification, WhatsAppTemplate

admin.site.register(BusinessProfile)
admin.site.register(WhatsAppTemplate)
admin.site.register(Notification)
