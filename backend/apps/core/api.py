"""Consistent API error format: {"error": {"code", "message", "details"}}."""
from rest_framework.views import exception_handler as drf_handler


def exception_handler(exc, context):
    response = drf_handler(exc, context)
    if response is None:
        return None
    data = response.data
    message = data.get("detail") if isinstance(data, dict) and "detail" in data else "Request failed"
    response.data = {
        "error": {"code": response.status_code, "message": str(message),
                  "details": None if isinstance(data, dict) and "detail" in data else data}
    }
    return response


from drf_spectacular.utils import extend_schema
from rest_framework.response import Response
from rest_framework.views import APIView
from apps.accounts.permissions import CapabilityPermission, IsHallStaff


class NotificationsView(APIView):
    """Pending booking requests, upcoming events (3 days), and pending balances (Owner/Manager)."""
    permission_classes = [IsHallStaff, CapabilityPermission]

    @extend_schema(responses={200: dict})
    def get(self, request):
        from .notifications import get_notifications
        items = get_notifications(request.user)
        out = []
        for i in items:
            b = i["booking"]
            row = {
                "type": i["type"],
                "booking": b.id,
                "booking_code": b.booking_code,
                "customer": b.customer.name,
                "hall": b.hall.name,
                "date": i["date"],
                "days": i["days"],
                "balance": i.get("balance"),
            }
            if i["type"] == "booking_request":
                notif = i["notification"]
                row.update({
                    "notification_id": notif.id,
                    "title": notif.title,
                    "message": notif.message,
                    "mobile": b.customer.mobile,
                    "email": b.submitted_email or b.customer.email,
                    "time_display": b.time_display,
                    "event_type": b.get_event_type_display(),
                    "guests": b.guests,
                    "submitted_at": b.created_at,
                })
                if request.user.is_manager_or_above:
                    row["total_rent"] = b.total_rent
            out.append(row)
        return Response({"count": len(out), "items": out})
