from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import User


@admin.register(User)
class HBUserAdmin(UserAdmin):
    list_display = ("username", "mobile", "role", "is_active")
    fieldsets = UserAdmin.fieldsets + (("Hall Booking", {"fields": ("mobile", "role", "language")}),)
    add_fieldsets = UserAdmin.add_fieldsets + (("Hall Booking", {"fields": ("mobile", "role", "language")}),)
