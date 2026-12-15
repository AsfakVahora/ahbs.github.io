from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers
from .models import User


class UserSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, required=False, validators=[validate_password])

    class Meta:
        model = User
        fields = ["id", "username", "first_name", "last_name", "email", "mobile", "role", "language", "is_active", "password"]

    def validate(self, attrs):
        if self.instance and self.instance.pk == self.context['request'].user.pk:
            if attrs.get('role',self.instance.role) != 'owner' or not attrs.get('is_active',self.instance.is_active):
                raise serializers.ValidationError('You cannot remove your own Owner access.')
        return attrs

    def create(self, data):
        pw = data.pop("password", None)
        user = User(**data)
        user.set_password(pw) if pw else user.set_unusable_password()
        user.save()
        return user

    def update(self, instance, data):
        changed=any(k in data and getattr(instance,k)!=data[k] for k in ['role','is_active']) or bool(data.get('password'))
        pw = data.pop("password", None)
        for k, v in data.items():
            setattr(instance, k, v)
        if pw:
            instance.set_password(pw)
        instance.save()
        if changed:
            from apps.workspace.security import invalidate_sessions,audit
            invalidate_sessions(instance)
            audit(self.context['request'].user,'Staff profile access changed',instance.username)
        return instance
