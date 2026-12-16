"""Granular restrictions respect the existing role ceiling; social delegation is explicit."""
CAPABILITIES = {
    'bookings_view': ('View bookings and calendar', 'all'),
    'bookings_create': ('Create bookings', 'all'),
    'bookings_edit': ('Edit bookings', 'all'),
    'payments': ('Record payments and refunds', 'all'),
    'bookings_cancel': ('Cancel bookings', 'manager'),
    'bookings_delete': ('Delete bookings and payments', 'manager'),
    'expenses': ('Manage expenses', 'manager'),
    'reports': ('View reports and analytics', 'manager'),
    'halls': ('Manage halls', 'manager'),
    'social': ('Create and manage social drafts', 'delegatable'),
    'social_approve': ('Approve, schedule and record published posts', 'manager'),
}

CUSTOMER_ALLOWED_ROUTES = {
    'set_language',
    'logout',
    'password_change',
    'password_reset',
    'password_reset_done',
    'password_reset_confirm',
    'password_reset_complete',
    'manifest',
    'service_worker',
    'offline',
    'healthz',
}


def can_access(user, key):
    if not user.is_authenticated or not user.is_active or not user.is_hall_staff:
        return False
    if user.is_owner:
        return True
    if key not in CAPABILITIES:
        return False
    ceiling = CAPABILITIES[key][1]
    baseline = (ceiling == 'all' and user.is_hall_staff) or user.is_manager_or_above
    if ceiling == 'delegatable':
        return user.access_rules.get(key, baseline) is True
    return baseline and user.access_rules.get(key, True) is not False


def route_capability(name, method='GET'):
    routes = {
        'dashboard':'bookings_view','api_dashboard':'bookings_view','notifications':'bookings_view','notifications_count':'bookings_view','api_notifications':'bookings_view','booking_list':'bookings_view','booking_detail':'bookings_view','calendar':'bookings_view','booking_whatsapp':'bookings_view',
        'booking_new':'bookings_create','booking_edit':'bookings_edit','booking_approve':'bookings_edit','booking_reject':'bookings_edit','payment_add':'payments',
        'booking_cancel':'bookings_cancel','booking_delete':'bookings_delete','payment_delete':'bookings_delete',
        'expense_list':'expenses','expense_new':'expenses','expense_edit':'expenses','expense_delete':'expenses','category_add':'expenses',
        'reports':'reports','export_xlsx':'reports','export_csv':'reports','export_pdf':'reports',
        'hall_list':'halls','hall_new':'halls','hall_edit':'halls','social':'social','social_create':'social',
        'social_edit':'social','social_action':'social','social_connections':'social','insights':'reports',
        'receipt':'bookings_view','api_calendar':'bookings_view','api_report':'reports',
    }
    if name in routes:return routes[name]
    if name.startswith('report_'):return 'reports'
    if name.startswith(('expense-', 'expense-category-')):return 'expenses'
    if name.startswith('hall-'):return 'bookings_view' if method in ('GET','HEAD','OPTIONS') else 'halls'
    if name.startswith('booking-'):
        return 'bookings_view' if method in ('GET','HEAD','OPTIONS') else 'bookings_delete' if method=='DELETE' else 'bookings_create' if method=='POST' else 'bookings_edit'
    if name.startswith('customer-'):return 'bookings_view'
    if name.startswith('payment-'):return 'bookings_view' if method in ('GET','HEAD','OPTIONS') else 'bookings_delete' if method=='DELETE' else 'payments'
    return None


def request_allowed(user, request):
    match = getattr(request, 'resolver_match', None)
    name = (match.url_name if match else '') or ''
    if user.is_customer:
        if name == 'media':
            path = match.kwargs.get('path', '')
            return path.startswith(('halls/', 'logo/'))
        if name in CUSTOMER_ALLOWED_ROUTES or name.startswith(('customer_', 'public_')):
            return True
        return False
    key = route_capability(name, request.method)
    if key and not can_access(user,key):return False
    if key in ('bookings_create','bookings_edit','payments','bookings_cancel','bookings_delete') and not can_access(user,'bookings_view'):return False
    if name=='media':
        path=match.kwargs.get('path','')
        if path.startswith('social/') and not can_access(user,'social'):return False
        if path.startswith('bills/') and not can_access(user,'expenses'):return False
    if key in ('bookings_create','bookings_edit') and request.method not in ('GET','HEAD','OPTIONS'):
        from decimal import Decimal, InvalidOperation
        data=getattr(request,'data',request.POST)
        try: advance=Decimal(str(data.get('advance',0) or 0))
        except (InvalidOperation,TypeError,ValueError):advance=Decimal('0')
        if not request.path.startswith('/api/') and data.get('status')=='cancelled' and not can_access(user,'bookings_cancel'):return False
        if advance.is_finite() and advance>0 and not can_access(user,'payments'):return False
    return True
