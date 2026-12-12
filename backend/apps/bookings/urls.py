from django.urls import path
from . import views

urlpatterns = [
    path("bookings/", views.booking_list, name="booking_list"),
    path("bookings/new/", views.booking_create, name="booking_new"),
    path("bookings/<int:pk>/", views.booking_detail, name="booking_detail"),
    path("bookings/<int:pk>/edit/", views.booking_edit, name="booking_edit"),
    path("bookings/<int:pk>/cancel/", views.booking_cancel, name="booking_cancel"),
    path("bookings/<int:pk>/delete/", views.booking_delete, name="booking_delete"),
    path("bookings/<int:pk>/payments/add/", views.payment_add, name="payment_add"),
    path("bookings/<int:pk>/whatsapp/<str:key>/", views.booking_whatsapp, name="booking_whatsapp"),
    path("payments/<int:pk>/delete/", views.payment_delete, name="payment_delete"),
    path("calendar/", views.calendar_page, name="calendar"),
]
