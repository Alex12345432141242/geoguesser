import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models
import django.utils.timezone

class Migration(migrations.Migration):
    initial=True
    dependencies=[migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations=[
        migrations.CreateModel(name='GameConfig',fields=[('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),('started_at',models.DateTimeField(blank=True,null=True)),('ends_on',models.DateField(blank=True,null=True)),('decay_km',models.FloatField(default=1800))]),
        migrations.CreateModel(name='Photo',fields=[('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),('mode',models.CharField(choices=[('warmup','Разминка'),('main','Основная игра')],max_length=8)),('image',models.ImageField(upload_to='private/originals/')),('description',models.CharField(blank=True,max_length=240)),('latitude',models.FloatField(blank=True,null=True)),('longitude',models.FloatField(blank=True,null=True)),('exif_latitude',models.FloatField(blank=True,editable=False,null=True)),('exif_longitude',models.FloatField(blank=True,editable=False,null=True)),('day',models.PositiveSmallIntegerField(default=1,help_text='День основной игры, начиная с 1')),('order',models.PositiveSmallIntegerField(default=1)),('published',models.BooleanField(default=False)),('display_image',models.ImageField(blank=True,editable=False,upload_to='photos/optimized/')),('created_at',models.DateTimeField(auto_now_add=True))],options={'ordering':['day','order']}),
        migrations.CreateModel(name='Guess',fields=[('id',models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name='ID')),('latitude',models.FloatField()),('longitude',models.FloatField()),('distance_km',models.FloatField()),('score',models.PositiveSmallIntegerField()),('created_at',models.DateTimeField(default=django.utils.timezone.now)),('photo',models.ForeignKey(on_delete=django.db.models.deletion.CASCADE,related_name='guesses',to='game.photo')),('player',models.ForeignKey(on_delete=django.db.models.deletion.CASCADE,related_name='guesses',to=settings.AUTH_USER_MODEL))],options={'ordering':['-created_at']}),
        migrations.AddConstraint(model_name='photo',constraint=models.UniqueConstraint(fields=('mode','day','order'),name='unique_photo_slot')),
        migrations.AddConstraint(model_name='guess',constraint=models.UniqueConstraint(fields=('player','photo'),name='one_guess_per_photo')),
    ]
