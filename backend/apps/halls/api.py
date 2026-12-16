from apps.accounts.permissions import CapabilityPermission
from rest_framework import viewsets
from apps.accounts.permissions import ReadAnyWriteManager
from .models import Hall
from .serializers import HallSerializer


class HallViewSet(viewsets.ModelViewSet):
    queryset = Hall.objects.all()
    serializer_class = HallSerializer
    permission_classes = [ReadAnyWriteManager, CapabilityPermission]
    filterset_fields = ["is_active"]
    search_fields = ["name"]
