from django.urls import path
from . import customer_views, views

urlpatterns = [
    path("availability/", customer_views.public_availability, name="public_availability"),
    path("portal/", customer_views.customer_portal, name="customer_portal"),
    path("portal/bookings/<int:pk>/", customer_views.customer_booking_detail, name="customer_booking_detail"),
    path("portal/book/", customer_views.customer_booking_create, name="customer_booking_create"),
    path("bookings/", views.booking_list, name="booking_list"),
    path("bookings/new/", views.booking_create, name="booking_new"),
    path("bookings/<int:pk>/", views.booking_detail, name="booking_detail"),
    path("bookings/<int:pk>/edit/", views.booking_edit, name="booking_edit"),
    path("bookings/<int:pk>/approve/", views.booking_approve, name="booking_approve"),
    path("bookings/<int:pk>/reject/", views.booking_reject, name="booking_reject"),
    path("bookings/<int:pk>/cancel/", views.booking_cancel, name="booking_cancel"),
    path("bookings/<int:pk>/delete/", views.booking_delete, name="booking_delete"),
    path("bookings/<int:pk>/payments/add/", views.payment_add, name="payment_add"),
    path("bookings/<int:pk>/whatsapp/<str:key>/", views.booking_whatsapp, name="booking_whatsapp"),
    path("payments/<int:pk>/delete/", views.payment_delete, name="payment_delete"),
    path("calendar/", views.calendar_page, name="calendar"),
]
