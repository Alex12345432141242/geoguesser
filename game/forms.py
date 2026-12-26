from django import forms
from django.core.validators import FileExtensionValidator
from .models import PlayerProfile

class PlayerProfileForm(forms.Form):
    name=forms.CharField(max_length=150,label='Отображаемое имя')
    avatar=forms.ImageField(required=False,label='Фотография профиля',validators=[FileExtensionValidator(['jpg','jpeg','png','webp'])])
    clear_avatar=forms.BooleanField(required=False,label='Удалить текущую фотографию')
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self.fields['name'].widget.attrs.update({'class':'form-control','autocomplete':'nickname'})
        self.fields['avatar'].widget.attrs.update({'class':'form-control','accept':'image/jpeg,image/png,image/webp'})
    def clean_avatar(self):
        image=self.cleaned_data.get('avatar')
        if image and image.size>3*1024*1024:
            raise forms.ValidationError('Максимальный размер аватарки — 3 МБ.')
        return image
