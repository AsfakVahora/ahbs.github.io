from apps.accounts.permissions import CapabilityPermission
from rest_framework import serializers, viewsets
from apps.accounts.permissions import IsManagerOrAbove
from .models import Expense, ExpenseCategory


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = ExpenseCategory
        fields = ["id", "name", "name_hi", "name_gu", "is_active"]


class ExpenseSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source="category.display_name", read_only=True)

    class Meta:
        model = Expense
        fields = ["id", "date", "category", "category_name", "amount", "mode", "note", "bill"]


class ExpenseViewSet(viewsets.ModelViewSet):
    queryset = Expense.objects.select_related("category")
    serializer_class = ExpenseSerializer
    permission_classes = [IsManagerOrAbove, CapabilityPermission]
    filterset_fields = {"category": ["exact"], "mode": ["exact"], "date": ["gte", "lte", "exact"]}
    search_fields = ["note", "category__name"]

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user)


class ExpenseCategoryViewSet(viewsets.ModelViewSet):
    queryset = ExpenseCategory.objects.all()
    serializer_class = CategorySerializer
    permission_classes = [IsManagerOrAbove, CapabilityPermission]
