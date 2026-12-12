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


class NotificationsView(APIView):
    """Upcoming events (3 days) and pending balances (Owner/Manager)."""
    @extend_schema(responses={200: dict})
    def get(self, request):
        from .notifications import get_notifications
        items = get_notifications(request.user)
        return Response({"count": len(items), "items": [
            {"type": i["type"], "booking": i["booking"].id, "customer": i["booking"].customer.name, "hall": i["booking"].hall.name,
             "date": i["date"], "days": i["days"], "balance": i.get("balance")} for i in items]})
