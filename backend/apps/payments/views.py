from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from apps.accounts.decorators import staff_required
from .models import Payment
from .receipts import pick_language, render_receipt_html, render_receipt_pdf


def _payment(pk):
    return get_object_or_404(Payment.objects.select_related("booking__customer", "booking__hall"), pk=pk)


@login_required
@staff_required
def receipt_view(request, pk):
    p = _payment(pk)
    return HttpResponse(render_receipt_html(p, request.GET.get("lang"), request=request))


@login_required
@staff_required
def receipt_pdf(request, pk):
    p = _payment(pk)
    try:
        pdf = render_receipt_pdf(p, request.GET.get("lang"))
    except Exception:  # WeasyPrint / pango not installed
        return HttpResponse("PDF engine is not available on this server. Open the receipt and use Print -> Save as PDF.",
                            status=503, content_type="text/plain")
    resp = HttpResponse(pdf, content_type="application/pdf")
    resp["Content-Disposition"] = f'attachment; filename="{p.receipt_no}.pdf"'
    return resp
