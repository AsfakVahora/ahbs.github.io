import datetime as dt
from collections import OrderedDict
from decimal import Decimal
from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST
from apps.accounts.decorators import manager_required
from .forms import CategoryForm, ExpenseForm
from .models import Expense, ExpenseCategory


@manager_required
def expense_list(request):
    today = timezone.localdate()
    month = request.GET.get("month") or today.strftime("%Y-%m")
    try:
        y, m = map(int, month.split("-"))
        qs = Expense.objects.select_related("category").filter(date__year=y, date__month=m)
    except ValueError:
        month = today.strftime("%Y-%m"); qs = Expense.objects.select_related("category").filter(date__year=today.year, date__month=today.month)
    cat = request.GET.get("category", "")
    if cat.isdigit():
        qs = qs.filter(category_id=cat)
    day = request.GET.get("date")
    if day:
        qs = qs.filter(date=day)
    total = qs.aggregate(t=Sum("amount"))["t"] or Decimal("0")
    by_cat = qs.values("category__name", "category__name_hi", "category__name_gu").annotate(t=Sum("amount")).order_by("-t")
    page = Paginator(qs, 40).get_page(request.GET.get("page"))
    days = OrderedDict()
    for e in page.object_list:  # group per day with a daily total
        d = days.setdefault(e.date, {"items": [], "total": Decimal("0")})
        d["items"].append(e); d["total"] += e.amount
    params = request.GET.copy(); params.pop("page", None)
    return render(request, "expenses/list.html", {
        "days": days, "page": page, "month": month, "total": total, "by_cat": by_cat, "date": day or "",
        "categories": ExpenseCategory.objects.filter(is_active=True), "cat": cat, "cform": CategoryForm(),
        "qs": params.urlencode()})


def _form(request, instance=None):
    form = ExpenseForm(request.POST or None, request.FILES or None, instance=instance)
    if request.method == "POST" and form.is_valid():
        exp = form.save(commit=False)
        if not exp.created_by_id:
            exp.created_by = request.user
        exp.save()
        messages.success(request, _("Expense saved."))
        return redirect("expense_list")
    return render(request, "expenses/form.html", {"form": form, "expense": instance})


@manager_required
def expense_create(request):
    return _form(request)


@manager_required
def expense_edit(request, pk):
    return _form(request, get_object_or_404(Expense, pk=pk))


@manager_required
@require_POST
def expense_delete(request, pk):
    get_object_or_404(Expense, pk=pk).delete()
    messages.success(request, _("Expense deleted."))
    return redirect("expense_list")


@manager_required
@require_POST
def category_add(request):
    form = CategoryForm(request.POST)
    if form.is_valid():
        form.save()
        messages.success(request, _("Category added."))
    else:
        messages.error(request, _("Could not add category (name missing or already exists)."))
    return redirect("expense_list")
