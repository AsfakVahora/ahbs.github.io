from pathlib import Path
from django import forms
from django.utils import timezone
from apps.bookings.forms import style
from .models import PLATFORMS, SocialPost, SocialAccount

class SocialPostForm(forms.ModelForm):
    platforms=forms.MultipleChoiceField(choices=PLATFORMS,widget=forms.CheckboxSelectMultiple)
    class Meta:
        model=SocialPost
        fields=['title','caption','kind','platforms','asset','scheduled_at']
        widgets={'caption':forms.Textarea(attrs={'rows':5,'placeholder':'Write a caption, add venue details and hashtags…'}),'scheduled_at':forms.DateTimeInput(format='%Y-%m-%dT%H:%M',attrs={'type':'datetime-local'})}
    def __init__(self,*a,**kw):
        super().__init__(*a,**kw);style(self)
        self.fields['platforms'].widget.attrs['class']='studio-platforms'
        self.fields['scheduled_at'].help_text='Venue time: Asia/Kolkata. Required when submitting for approval or scheduling.'
        self.fields['asset'].help_text='JPG, PNG, WebP, MP4 or WebM · up to 100 MB. Uploaded media stays private.'
    def clean(self):
        data=super().clean();asset=data.get('asset');kind=data.get('kind');platforms=data.get('platforms',[])
        if kind=='text' and any(p in platforms for p in ['instagram','youtube']):self.add_error('kind','Instagram and YouTube require media; choose an image or video.')
        if 'youtube' in platforms and kind!='video':self.add_error('kind','YouTube posts require a video.')
        if asset:
            ext=Path(asset.name).suffix.lower()
            if kind=='image' and ext not in ['.jpg','.jpeg','.png','.webp']:self.add_error('asset','Choose an image for an image post.')
            if kind=='video' and ext not in ['.mp4','.webm']:self.add_error('asset','Choose an MP4 or WebM video.')
        return data

class ConnectionForm(forms.ModelForm):
    class Meta:
        model=SocialAccount
        fields=['handle','account_id','business_account','api_application','approval_requested','notes']
        widgets={'notes':forms.Textarea(attrs={'rows':3})}
    def __init__(self,*a,**kw):
        super().__init__(*a,**kw);style(self)
