from apps.accounts.permissions import CapabilityPermission, IsHallStaff, IsOwner
from drf_spectacular.utils import extend_schema
from rest_framework import viewsets
from rest_framework.response import Response
from rest_framework.views import APIView
from .models import User
from .serializers import UserSerializer


class MeView(APIView):
    permission_classes = [IsHallStaff, CapabilityPermission]

    @extend_schema(responses=UserSerializer)
    def get(self, request):
        return Response(UserSerializer(request.user).data)


class UserViewSet(viewsets.ModelViewSet):
    """User management - Owner only."""
    queryset = User.objects.all().order_by("id")
    serializer_class = UserSerializer
    permission_classes = [IsOwner, CapabilityPermission]
    search_fields = ["username", "mobile", "first_name"]

    def perform_destroy(self, instance):
        from rest_framework.exceptions import PermissionDenied
        if instance.is_owner:raise PermissionDenied('Owner accounts cannot be deleted here.')
        from apps.workspace.security import invalidate_sessions,audit
        invalidate_sessions(instance)
        audit(self.request.user,'Staff account deleted',instance.username)
        instance.delete()
