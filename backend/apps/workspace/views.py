import json
from urllib.parse import urlparse
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import render,redirect,get_object_or_404
from django.utils import timezone
from django.views.decorators.http import require_POST
from apps.accounts.access import CAPABILITIES
from apps.accounts.decorators import owner_required
from apps.accounts.models import User
from .analytics import metrics
from .forms import SocialPostForm, ConnectionForm
from .models import SocialPost, SocialAccount, AdminAudit, PLATFORMS
from .security import audit, invalidate_sessions

def social_required(user):
    if not user.can_access('social'):raise PermissionDenied

@login_required
def metrics_data(request):
    if not request.user.can_access('bookings_view'):raise PermissionDenied
    hall=request.GET.get('hall','')
    return JsonResponse(metrics(request.user,request.GET.get('months',6),int(hall) if hall.isdigit() else None))

@login_required
def insights(request):
    if not request.user.can_access('reports'):raise PermissionDenied
    from apps.halls.models import Hall
    return render(request,'workspace/insights.html',{'halls':Hall.objects.filter(is_active=True)})

@login_required
def social(request):
    social_required(request.user)
    qs=SocialPost.objects.select_related('created_by','approved_by')
    status=request.GET.get('status','')
    if status in SocialPost.Status.values:qs=qs.filter(status=status)
    q=request.GET.get('q','').strip()
    if q:qs=qs.filter(title__icontains=q)
    counts={s:SocialPost.objects.filter(status=s).count() for s in SocialPost.Status.values}
    accounts={a.platform:a for a in SocialAccount.objects.all()}
    from django.core.paginator import Paginator
    return render(request,'workspace/social.html',{'posts':Paginator(qs,12).get_page(request.GET.get('page')),'counts':counts,'selected':status,'q':q,
        'status_choices':SocialPost.Status.choices,'platforms':[{'key':k,'name':n,'account':accounts.get(k)} for k,n in PLATFORMS]})

@login_required
def social_editor(request,pk=None):
    social_required(request.user)
    post=get_object_or_404(SocialPost,pk=pk) if pk else None
    if post and post.status not in ['draft','review','blocked','cancelled']:
        messages.error(request,'Only drafts, review, cancelled or blocked posts can be edited. Cancel a schedule before editing.');return redirect('social')
    form=SocialPostForm(request.POST or None,request.FILES or None,instance=post)
    if request.method=='POST' and form.is_valid():
        item=form.save(commit=False)
        if not item.created_by_id:item.created_by=request.user
        submit=request.POST.get('intent')=='review'
        if submit and (not item.scheduled_at or item.scheduled_at<=timezone.now()):form.add_error('scheduled_at','Choose a future date to submit for approval.')
        elif submit and item.kind!='text' and not item.asset:form.add_error('asset','Upload media before submitting for approval.')
        else:
            item.status='review' if submit else 'draft';item.approved_by=None;item.last_error='';item.manual_urls={};item.published_url='';item.published_at=None;item.save()
            audit(request.user,'Social post submitted' if submit else 'Social draft saved',item.title)
            messages.success(request,'Post submitted for approval.' if submit else 'Draft saved.');return redirect('social')
    return render(request,'workspace/social_editor.html',{'form':form,'post':post})

@login_required
@require_POST
def social_action(request,pk):
    social_required(request.user)
    with transaction.atomic():
        post=get_object_or_404(SocialPost.objects.select_for_update(),pk=pk)
        action=request.POST.get('action')
        if action=='duplicate':
            SocialPost.objects.create(title=(post.title+' (copy)')[:160],caption=post.caption,platforms=post.platforms,kind=post.kind,created_by=request.user)
            audit(request.user,'Social draft duplicated',post.title)
        elif action=='cancel' and post.status!='published':
            post.status='cancelled';post.save();audit(request.user,'Social schedule cancelled',post.title)
        elif action in ['approve','manual']:
            if not request.user.can_access('social_approve'):raise PermissionDenied
            if action=='approve':
                if post.status not in ['review','blocked']:messages.error(request,'Only submitted or blocked posts can be scheduled.');return redirect('social')
                if not post.scheduled_at or post.scheduled_at<=timezone.now():messages.error(request,'Edit the post and choose a future schedule first.');return redirect('social')
                if post.kind!='text' and not post.asset:messages.error(request,'Media is required before approval.');return redirect('social')
                post.status='scheduled';post.approved_by=request.user;post.last_error='Publishing awaits approved platform API connections.'
            else:
                if post.status not in ['scheduled','blocked']:messages.error(request,'Approve a post before recording manual publication.');return redirect('social')
                url=request.POST.get('published_url','').strip();host=(urlparse(url).hostname or '').lower()
                platform=request.POST.get('platform','')
                domains={'instagram':['instagram.com'],'facebook':['facebook.com'],'youtube':['youtube.com','youtu.be'],'whatsapp':['whatsapp.com']}.get(platform,[])
                if len(url)>500 or platform not in post.platforms or urlparse(url).scheme!='https' or not any(host==d or host.endswith('.'+d) for d in domains):messages.error(request,'Choose a target platform and enter its HTTPS published post link.');return redirect('social')
                post.manual_urls={**post.manual_urls,platform:url};post.published_url=url
                if all(p in post.manual_urls for p in post.platforms):post.status='published';post.published_at=timezone.now()
                post.last_error=''
            post.save();audit(request.user,'Social post approved' if action=='approve' else 'Manual publication recorded',post.title)
        else:messages.error(request,'Choose a valid action.');return redirect('social')
    messages.success(request,'Post updated. Automatic publishing remains unavailable until API connections are implemented and approved.');return redirect('social')

@login_required
@owner_required
def connections(request):
    key=request.GET.get('platform',request.POST.get('platform','instagram'))
    if key not in dict(PLATFORMS):key='instagram'
    account,_=SocialAccount.objects.get_or_create(platform=key)
    form=ConnectionForm(request.POST or None,instance=account)
    if request.method=='POST' and form.is_valid():
        form.save();audit(request.user,'Social connection checklist updated',key);messages.success(request,'Setup details saved. This does not connect or authorize the platform.');return redirect('social_connections')
    return render(request,'workspace/connections.html',{'form':form,'platform':key,'platform_name':dict(PLATFORMS)[key],'platforms':PLATFORMS})

@login_required
@owner_required
def team(request):
    people=list(User.objects.order_by('id'))
    for person in people:
        person.permission_rows=[{'key':k,'label':label,'allowed':person.can_access(k),'editable':not person.is_owner and (ceiling in ['all','delegatable'] or person.is_manager_or_above)} for k,(label,ceiling) in CAPABILITIES.items()]
    return render(request,'workspace/team.html',{'people':people,'active_count':sum(p.is_active for p in people),'revoked_count':sum(not p.is_active for p in people),'audit_rows':AdminAudit.objects.filter(action__startswith='Staff').select_related('actor')[:12]})

@login_required
@owner_required
@require_POST
def team_action(request,pk):
    with transaction.atomic():
        person=get_object_or_404(User.objects.select_for_update(),pk=pk)
        if person.pk==request.user.pk or person.is_owner:messages.error(request,'Owner accounts must be managed through the existing owner-protected user form.');return redirect('team')
        action=request.POST.get('action')
        if action=='permissions':
            rules={}
            for k,(_,ceiling) in CAPABILITIES.items():
                allowed=k in request.POST.getlist('permissions')
                if ceiling in ['all','delegatable'] or person.is_manager_or_above:rules[k]=allowed
            person.access_rules=rules;person.save(update_fields=['access_rules']);audit(request.user,'Staff permissions updated',person.username,json.dumps(rules))
        elif action in ['revoke','restore']:
            person.is_active=action=='restore';person.save(update_fields=['is_active']);audit(request.user,'Staff access '+('restored' if person.is_active else 'revoked'),person.username)
        elif action=='sessions':audit(request.user,'Staff sessions revoked',person.username)
        else:messages.error(request,'Unknown action.');return redirect('team')
        invalidate_sessions(person)
    messages.success(request,'Staff access updated. Existing web sessions and API tokens were revoked.');return redirect('team')

@login_required
@owner_required
def audit_log(request):
    from django.core.paginator import Paginator
    rows=AdminAudit.objects.select_related('actor')
    q=request.GET.get('q','').strip()
    if q:rows=rows.filter(action__icontains=q)
    return render(request,'workspace/audit.html',{'rows':Paginator(rows,30).get_page(request.GET.get('page')),'q':q})
