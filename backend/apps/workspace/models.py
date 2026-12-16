from pathlib import Path
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator
from django.db import models

PLATFORMS = [('instagram','Instagram'),('facebook','Facebook'),('youtube','YouTube'),('whatsapp','WhatsApp')]

def validate_asset(file):
    if file.size > 100*1024*1024:raise ValidationError('Media must be smaller than 100 MB.')
    ext=Path(file.name).suffix.lower()
    pos=file.tell();head=file.read(32);file.seek(pos)
    signatures={'.jpg':head.startswith(b'\xff\xd8\xff'),'.jpeg':head.startswith(b'\xff\xd8\xff'),'.png':head.startswith(b'\x89PNG\r\n\x1a\n'),'.webp':head.startswith(b'RIFF') and head[8:12]==b'WEBP','.mp4':head[4:8]==b'ftyp','.webm':head.startswith(b'\x1aE\xdf\xa3')}
    if not signatures.get(ext):raise ValidationError('Upload a valid JPG, PNG, WebP, MP4 or WebM file.')

class SocialAccount(models.Model):
    platform=models.CharField(max_length=16,choices=PLATFORMS,unique=True)
    handle=models.CharField(max_length=120,blank=True)
    account_id=models.CharField(max_length=120,blank=True)
    business_account=models.BooleanField(default=False)
    api_application=models.BooleanField(default=False)
    approval_requested=models.BooleanField(default=False)
    notes=models.TextField(blank=True,max_length=1000)
    updated_at=models.DateTimeField(auto_now=True)

class SocialPost(models.Model):
    class Status(models.TextChoices):
        DRAFT='draft','Draft'
        REVIEW='review','Awaiting approval'
        SCHEDULED='scheduled','Scheduled · connection required'
        BLOCKED='blocked','Needs connection'
        PUBLISHED='published','Posted manually'
        CANCELLED='cancelled','Cancelled'
    title=models.CharField(max_length=160)
    caption=models.TextField(max_length=5000,blank=True)
    platforms=models.JSONField(default=list)
    kind=models.CharField(max_length=10,choices=[('image','Image'),('video','Video'),('text','Text')],default='image')
    asset=models.FileField(upload_to='social/%Y/%m/',blank=True,validators=[FileExtensionValidator(['jpg','jpeg','png','webp','mp4','webm']),validate_asset])
    scheduled_at=models.DateTimeField(null=True,blank=True)
    status=models.CharField(max_length=12,choices=Status.choices,default=Status.DRAFT)
    manual_urls=models.JSONField(default=dict,blank=True)
    published_url=models.URLField(blank=True,max_length=500)
    published_at=models.DateTimeField(null=True,blank=True)
    last_error=models.CharField(max_length=500,blank=True)
    created_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.SET_NULL,null=True,related_name='social_posts')
    approved_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.SET_NULL,null=True,blank=True,related_name='+')
    created_at=models.DateTimeField(auto_now_add=True)
    updated_at=models.DateTimeField(auto_now=True)
    class Meta:
        ordering=['-created_at']
        indexes=[models.Index(fields=['status','scheduled_at'])]

class AdminAudit(models.Model):
    actor=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.SET_NULL,null=True,related_name='+')
    action=models.CharField(max_length=80)
    subject=models.CharField(max_length=180)
    details=models.TextField(blank=True)
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:ordering=['-created_at','-id']
