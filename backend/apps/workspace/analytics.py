"""Cash-based financial charts and distinct booked-slot occupancy."""
import datetime as dt
from collections import Counter
from decimal import Decimal
from django.utils import timezone
from apps.bookings.models import Booking
from apps.bookings.services import with_money
from apps.halls.models import Hall
from apps.reports.services import build_report

def metrics(user, months=6, hall_id=None, today=None):
    today=today or timezone.localdate()
    try:months=int(months)
    except (ValueError,TypeError):months=6
    months=months if months in (3,6,12) else 6
    index=today.year*12+today.month-1-(months-1)
    start=dt.date(index//12,index%12+1,1)
    base=Booking.objects.all()
    if hall_id:base=base.filter(hall_id=hall_id)
    rows=list(base.filter(start_date__gte=start,start_date__lte=today).values('start_date','status','event_type','hall__name'))
    labels=[]
    for n in range(months):
        idx=index+n;labels.append(f'{idx//12}-{idx%12+1:02d}')
    counts=Counter(b['start_date'].strftime('%Y-%m') for b in rows if b['status'] not in ('cancelled','rejected','pending'))
    status=Counter(b['status'] for b in rows)
    events=Counter(b['event_type'] for b in rows if b['status'] not in ('cancelled','rejected','pending'))
    halls=list(Hall.objects.filter(is_active=True).values('id','name'))
    if hall_id:halls=[h for h in halls if h['id']==hall_id]
    end=today+dt.timedelta(days=29)
    slots=set();hall_slots=Counter()
    upcoming=base.exclude(status__in=('cancelled','rejected','pending')).filter(hall_id__in=[h['id'] for h in halls],start_date__lte=end,end_date__gte=today)
    for b in upcoming.values('hall_id','start_date','end_date','slot'):
        d=max(today,b['start_date'])
        while d<=min(end,b['end_date']):
            for slot in ([0,1] if b['slot']=='full' else [0] if b['slot']=='morning' else [1]):slots.add((b['hall_id'],d,slot))
            d+=dt.timedelta(days=1)
    for h,day,slot in slots:hall_slots[h]+=1
    result={'months':labels,'bookings':[counts[m] for m in labels], 'statuses':dict(status),'events':dict(events),
        'occupancy':round(len(slots)/max(1,len(halls)*60)*100),'hall_occupancy':[{'name':h['name'],'value':round(hall_slots[h['id']]/60*100)} for h in halls],
        'booking_count':sum(counts.values()),'cancellation_rate':round(status['cancelled']/max(1,len(rows))*100),
        'period':f'{start:%d %b %Y} – {today:%d %b %Y}', 'show_finance':user.can_access('reports')}
    if result['show_finance']:
        report=build_report(start,today,hall_id)
        result.update(income=[float(m['income']) for m in report['monthly']],expenses=[float(m['expenses']) for m in report['monthly']],
            net_income=float(report['income']),spend=float(report['expenses']),profit=float(report['net_profit']) if report['net_profit'] is not None else None,
            expense_categories=[{'name':c['name'],'value':float(c['total'])} for c in report['expense_categories']])
        due=with_money(base.exclude(status__in=('cancelled','rejected','pending'))).filter(balance_amt__gt=0).order_by('start_date').select_related('customer','hall')
        totals=list(due)
        result['pending']=float(sum((b.balance_amt for b in totals),Decimal('0')))
        result['overdue']=float(sum((b.balance_amt for b in totals if b.start_date<today),Decimal('0')))
        result['collection_queue']=[{'id':b.id,'name':b.customer.name,'hall':b.hall.name,'date':str(b.start_date),'balance':float(b.balance_amt),'overdue':b.start_date<today} for b in totals[:6]]
    return result
