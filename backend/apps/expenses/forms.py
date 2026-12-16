from django import forms
from django.utils.translation import gettext_lazy as _
from apps.bookings.forms import style
from .models import Expense, ExpenseCategory


class ExpenseForm(forms.ModelForm):
    class Meta:
        model = Expense
        fields = ["date", "category", "amount", "mode", "note", "bill"]
        widgets = {"date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")}

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.fields["category"].queryset = ExpenseCategory.objects.filter(is_active=True)
        style(self)
        self.fields["bill"].widget.attrs["accept"] = "image/*,.pdf,application/pdf"
        self.fields["bill"].help_text = _("JPG, PNG, WebP, or PDF (max 5 MB).")


class CategoryForm(forms.ModelForm):
    class Meta:
        model = ExpenseCategory
        fields = ["name", "name_hi", "name_gu"]
