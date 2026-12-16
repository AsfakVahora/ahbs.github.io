from django.contrib import admin
from django.utils.html import format_html
from .models import Expense, ExpenseCategory


@admin.register(Expense)
class ExpenseAdmin(admin.ModelAdmin):
    list_display = ("date", "category", "amount", "mode", "bill_link")
    list_filter = ("category", "mode", "date")
    search_fields = ("note", "category__name")

    @admin.display(description="Bill / Receipt")
    def bill_link(self, obj):
        if not obj.bill:
            return "-"
        return format_html('<a href="{}" target="_blank" rel="noopener">View</a>', obj.bill.url)


admin.site.register(ExpenseCategory)
