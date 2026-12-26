import math
from zoneinfo import ZoneInfo
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone
from django.core.validators import FileExtensionValidator
from django.core.files.images import get_image_dimensions

class GameConfig(models.Model):
    scheduled_start = models.DateTimeField(null=True, blank=True, help_text='Необязательное время старта по Москве')
    started_at = models.DateTimeField(null=True, blank=True)
    ends_on = models.DateField(null=True, blank=True)
    decay_km = models.FloatField(default=1800)
    @property
    def started(self): return self.started_at is not None
    @classmethod
    def current(cls):
        qs=cls.objects.all()
        active=qs.filter(started_at__isnull=False).order_by('-started_at','-pk').first()
        if active: return active
        scheduled=qs.filter(scheduled_start__isnull=False).order_by('-scheduled_start','-pk').first()
        if scheduled: return scheduled
        return qs.order_by('pk').first() or cls.objects.create()
    @property
    def days_total(self):
        start=self.started_at or self.scheduled_start
        if not start or not self.ends_on: return 0
        return max(0,(self.ends_on-start.astimezone(ZoneInfo('Europe/Moscow')).date()).days+1)
    def __str__(self): return 'Настройки игры'

class Photo(models.Model):
    WARMUP='warmup'; MAIN='main'
    MODES=[(WARMUP,'Разминка'),(MAIN,'Основная игра')]
    mode=models.CharField(max_length=8,choices=MODES)
    image=models.ImageField(upload_to='private/originals/')
    description=models.CharField(max_length=240,blank=True)
    latitude=models.FloatField(null=True,blank=True)
    longitude=models.FloatField(null=True,blank=True)
    exif_latitude=models.FloatField(null=True,blank=True,editable=False)
    exif_longitude=models.FloatField(null=True,blank=True,editable=False)
    day=models.PositiveSmallIntegerField(default=1,help_text='День основной игры, начиная с 1')
    order=models.PositiveSmallIntegerField(default=1)
    published=models.BooleanField(default=False)
    display_image=models.ImageField(upload_to='photos/optimized/',blank=True,editable=False)
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta: ordering=['day','order']; constraints=[models.UniqueConstraint(fields=['mode','day','order'],name='unique_photo_slot')]
    def clean(self):
        if self.published and (not self.image or self.latitude is None or self.longitude is None):
            raise ValidationError('Для публикации загрузите фото и укажите широту и долготу.')
        if (self.latitude is None) != (self.longitude is None):
            raise ValidationError('Укажите обе координаты или оставьте обе пустыми.')
        if self.latitude is not None and (not math.isfinite(self.latitude) or not -90 <= self.latitude <= 90): raise ValidationError({'latitude':'Широта должна быть от -90 до 90.'})
        if self.longitude is not None and (not math.isfinite(self.longitude) or not -180 <= self.longitude <= 180): raise ValidationError({'longitude':'Долгота должна быть от -180 до 180.'})
        if self.mode==self.WARMUP and self.day!=1: raise ValidationError({'day':'У разминки нет игровых дней.'})
        if self.mode==self.WARMUP and not 1<=self.order<=7: raise ValidationError({'order':'Номер фото разминки должен быть от 1 до 7.'})
        if self.mode==self.MAIN and not 1<=self.order<=99: raise ValidationError({'order':'Номер фото дня должен быть от 1 до 99.'})
    def save(self,*args,**kwargs):
        refresh_image=kwargs.pop('refresh_image',False)
        if self.pk and self.image:
            old=type(self).objects.filter(pk=self.pk).values_list('image',flat=True).first()
            refresh_image=refresh_image or (old and old!=self.image.name)
        super().save(*args,**kwargs)
        if self.image and (not self.display_image or refresh_image):
            from PIL import Image,ImageOps
            import io
            self.image.open('rb'); im=ImageOps.exif_transpose(Image.open(self.image)).convert('RGB'); im.thumbnail((1800,1400))
            buf=io.BytesIO(); im.save(buf,'WEBP',quality=84,method=6); buf.seek(0)
            from django.core.files.base import ContentFile
            self.display_image.save(f'{self.pk}.webp',ContentFile(buf.read()),save=False)
            super().save(update_fields=['display_image'])
    def __str__(self): return f'{self.get_mode_display()} · день {self.day} · #{self.order}'

class Guess(models.Model):
    player=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE,related_name='guesses')
    photo=models.ForeignKey(Photo,on_delete=models.CASCADE,related_name='guesses')
    latitude=models.FloatField(); longitude=models.FloatField()
    distance_km=models.FloatField(); score=models.PositiveSmallIntegerField()
    created_at=models.DateTimeField(default=timezone.now)
    class Meta: constraints=[models.UniqueConstraint(fields=['player','photo'],name='one_guess_per_photo')]; ordering=['-created_at']

class PlayerProfile(models.Model):
    user=models.OneToOneField(settings.AUTH_USER_MODEL,on_delete=models.CASCADE,related_name='game_profile')
    avatar=models.ImageField(upload_to='avatars/',blank=True,validators=[FileExtensionValidator(['jpg','jpeg','png','webp'])])
    def clean(self):
        if self.avatar and self.avatar.size>3*1024*1024: raise ValidationError({'avatar':'Размер аватарки не должен превышать 3 МБ.'})
    def __str__(self): return f'Аватар: {self.user}'
