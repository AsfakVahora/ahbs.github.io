from django.urls import path
from . import views

urlpatterns = [
    path("payments/<int:pk>/receipt/", views.receipt_view, name="receipt"),
    path("payments/<int:pk>/receipt.pdf", views.receipt_pdf, name="receipt_pdf"),
]
