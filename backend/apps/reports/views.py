from apps.accounts.permissions import CapabilityPermission
import json
from django.http import HttpResponse
from django.shortcuts import render
from django.utils import timezone
from rest_framework.response import Response
from rest_framework.views import APIView
from drf_spectacular.utils import OpenApiParameter, extend_schema
from apps.accounts.decorators import manager_required
from apps.accounts.permissions import IsManagerOrAbove
from apps.halls.models import Hall
from . import exports, services


@manager_required
def report_page(request):
    start, end, hall_id = services.parse_filters(request.GET)
    r = services.build_report(start, end, hall_id)
    chart = {"months": [m["month"] for m in r["monthly"]], "income": [float(m["income"]) for m in r["monthly"]],
             "expenses": [float(m["expenses"]) for m in r["monthly"]],
             "cat_labels": [c["name"] for c in r["expense_categories"]], "cat_values": [float(c["total"]) for c in r["expense_categories"]]}
    qs = request.GET.copy()
    qs.setdefault("from", start.isoformat()); qs.setdefault("to", end.isoformat())
    for k in ("month", "preset"):
        qs.pop(k, None)
    qs["from"], qs["to"] = start.isoformat(), end.isoformat()
    if hall_id:
        qs["hall"] = hall_id
    return render(request, "reports/index.html", {
        "r": r, "halls": Hall.objects.all(), "chart_json": json.dumps(chart), "qs": qs.urlencode(),
        "start": start.isoformat(), "end": end.isoformat(), "hall_id": hall_id})


def _stamp(r):
    return f"report-{r['start']}_{r['end']}"


@manager_required
def export_xlsx(request):
    r = services.build_report(*services.parse_filters(request.GET))
    resp = HttpResponse(exports.to_xlsx(r), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    resp["Content-Disposition"] = f'attachment; filename="{_stamp(r)}.xlsx"'
    return resp


@manager_required
def export_csv(request):
    r = services.build_report(*services.parse_filters(request.GET))
    resp = HttpResponse(exports.to_csv(r), content_type="text/csv; charset=utf-8")
    resp["Content-Disposition"] = f'attachment; filename="{_stamp(r)}.csv"'
    return resp


@manager_required
def export_pdf(request):
    r = services.build_report(*services.parse_filters(request.GET))
    try:
        pdf = exports.to_pdf(r, request.GET.get("lang"))
    except Exception:
        return HttpResponse("PDF engine is not available on this server (install pango). Use Excel/CSV instead.",
                            status=503, content_type="text/plain")
    resp = HttpResponse(pdf, content_type="application/pdf")
    resp["Content-Disposition"] = f'attachment; filename="{_stamp(r)}.pdf"'
    return resp


class ReportAPI(APIView):
    permission_classes = [IsManagerOrAbove, CapabilityPermission]

    @extend_schema(parameters=[OpenApiParameter("from", str), OpenApiParameter("to", str), OpenApiParameter("month", str, description="YYYY-MM"),
                               OpenApiParameter("hall", int)], responses={200: dict})
    def get(self, request):
        return Response(services.jsonable(services.build_report(*services.parse_filters(request.query_params))))
