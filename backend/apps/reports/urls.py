from django.urls import path
from . import views

urlpatterns = [
    path("reports/", views.report_page, name="reports"),
    path("reports/export.xlsx", views.export_xlsx, name="report_xlsx"),
    path("reports/export.csv", views.export_csv, name="report_csv"),
    path("reports/export.pdf", views.export_pdf, name="report_pdf"),
]
