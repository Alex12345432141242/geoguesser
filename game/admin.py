from datetime import timedelta
from zoneinfo import ZoneInfo
from django.contrib import admin, messages
from django import forms
from django.contrib.auth.models import User
from django.contrib.auth.admin import UserAdmin
from django.utils import timezone
from .models import GameConfig, Guess, Photo, PlayerProfile

class PlayerProfileInline(admin.StackedInline):
    model=PlayerProfile; extra=0; max_num=1
class PlayerAdmin(UserAdmin):
    list_display=('username','first_name','is_active','is_staff')
    inlines=[PlayerProfileInline]
admin.site.unregister(User); admin.site.register(User,PlayerAdmin)

class PhotoAdminForm(forms.ModelForm):
    class Meta: model=Photo; fields='__all__'
    def clean_image(self):
        image=self.cleaned_data.get('image')
        if image and image.size>12*1024*1024: raise forms.ValidationError('Максимальный размер файла — 12 МБ.')
        return image

@admin.register(Photo)
class PhotoAdmin(admin.ModelAdmin):
    form=PhotoAdminForm
    list_display=('id','mode','day','order','published','latitude','longitude','map_link'); list_filter=('mode','day','published'); search_fields=('description',); readonly_fields=('exif_latitude','exif_longitude','display_image')
    @admin.display(description='Карта')
    def map_link(self,obj):
        if obj.latitude is None or obj.longitude is None: return 'Координаты не заданы'
        from django.utils.html import format_html
        return format_html('<a href="https://www.openstreetmap.org/?mlat={}&mlon={}#map=12/{}/{}" target="_blank" rel="noopener">Открыть</a>',obj.latitude,obj.longitude,obj.latitude,obj.longitude)
    def save_model(self,request,obj,form,change): super().save_model(request,obj,form,change)
@admin.register(GameConfig)
class ConfigAdmin(admin.ModelAdmin):
    list_display=('id','scheduled_start','started_at','ends_on','decay_km')
    def has_add_permission(self,request): return not GameConfig.objects.exists()
    def has_delete_permission(self,request,obj=None): return False
    actions=['start_game','finish_game','reset_warmup']
    @admin.action(description='Запустить/назначить старт основной игры (проверить фото)')
    def start_game(self,request,queryset):
        cfg=queryset.first()
        if not cfg: return
        start=(cfg.scheduled_start or timezone.now()).astimezone(ZoneInfo('Europe/Moscow')).date()
        if not cfg.ends_on: self.message_user(request,'Перед стартом укажите дату окончания игры.',messages.ERROR); return
        days=(cfg.ends_on-start).days+1
        if days<1 or days>31: self.message_user(request,'Дата окончания должна быть позже даты старта; срок не более 31 дня.',messages.ERROR); return
        ready=Photo.objects.filter(mode='main',published=True,latitude__isnull=False,longitude__isnull=False)
        missing=[]
        for day in range(1,days+1):
            slots=list(ready.filter(day=day).order_by('order').values_list('order',flat=True))
            if not slots or slots!=list(range(1,len(slots)+1)): missing.append(day)
        if missing: self.message_user(request,'Для каждого игрового дня добавьте минимум одно опубликованное фото с координатами. Номера должны идти подряд с 1. Проверьте дни: '+', '.join(map(str,missing)),messages.ERROR); return
        cfg.started_at=cfg.scheduled_start or timezone.now(); cfg.save(); self.message_user(request,'Основная игра запланирована/запущена.')
    @admin.action(description='Завершить основную игру')
    def finish_game(self,request,queryset):
        for cfg in queryset: cfg.ends_on=timezone.now().astimezone(ZoneInfo('Europe/Moscow')).date()-timedelta(days=1); cfg.save()
    @admin.action(description='Сбросить результаты разминки')
    def reset_warmup(self,request,queryset): Guess.objects.filter(photo__mode='warmup').delete()
@admin.register(Guess)
class GuessAdmin(admin.ModelAdmin): list_display=('player','photo','score','distance_km','created_at'); list_filter=('photo__mode',)
