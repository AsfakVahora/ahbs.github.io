from django import forms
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
        self.fields["bill"].widget.attrs["accept"] = "image/*"


class CategoryForm(forms.ModelForm):
    class Meta:
        model = ExpenseCategory
        fields = ["name", "name_hi", "name_gu"]
