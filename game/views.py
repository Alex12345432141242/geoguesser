from zoneinfo import ZoneInfo
import math
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.db import IntegrityError, transaction
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from .models import GameConfig, Guess, Photo, PlayerProfile
from .forms import PlayerProfileForm
from .utils import distance_km, score_for_distance
MOSCOW=ZoneInfo('Europe/Moscow')
GOOD_SCORE_THRESHOLD=2500

def current_day(cfg, now=None):
    start=cfg.started_at or cfg.scheduled_start
    if not start: return 0
    now=(now or timezone.now()).astimezone(MOSCOW)
    return (now.date()-start.astimezone(MOSCOW).date()).days+1

def home(request):
    players=User.objects.filter(is_active=True,is_superuser=False).order_by('first_name','username').select_related('game_profile')
    cfg=GameConfig.current(); return render(request,'game/home.html',{'players':players,'cfg':cfg})

def select_player(request,user_id):
    if request.method!='POST': raise Http404
    player=get_object_or_404(User,pk=user_id,is_active=True,is_superuser=False)
    login(request,player,backend='django.contrib.auth.backends.ModelBackend')
    cfg=GameConfig.current()
    if cfg.started_at and cfg.started_at<=timezone.now(): return redirect('play',mode='main')
    return redirect('play',mode='warmup')

def logout_player(request): logout(request); return redirect('home')

@login_required
def hub(request):
    cfg=GameConfig.current()
    return redirect('play',mode='main' if cfg.started_at and cfg.started_at<=timezone.now() else 'warmup')

@login_required
def profile(request):
    prof,_=PlayerProfile.objects.get_or_create(user=request.user)
    form=PlayerProfileForm(request.POST or None,request.FILES or None,initial={'name':request.user.first_name or request.user.username})
    if request.method=='POST' and form.is_valid():
        request.user.first_name=form.cleaned_data['name'].strip(); request.user.save(update_fields=['first_name'])
        if form.cleaned_data['avatar']: prof.avatar=form.cleaned_data['avatar']
        elif form.cleaned_data['clear_avatar']: prof.avatar.delete(save=False)
        prof.full_clean(); prof.save(); messages.success(request,'Профиль обновлён.'); return redirect('profile')
    return render(request,'game/profile.html',{'profile':prof,'form':form})

@login_required
def play(request,mode):
    if mode not in ('main','warmup'): raise Http404
    cfg=GameConfig.current(); today=current_day(cfg)
    started=bool(cfg.started_at and cfg.started_at<=timezone.now())
    if mode=='warmup' and started: return redirect('play',mode='main')
    if mode=='main':
        start=cfg.started_at or cfg.scheduled_start
        if not start or start>timezone.now(): return render(request,'game/play.html',{'waiting':True,'mode':mode,'cfg':cfg})
        if today<1 or (cfg.ends_on and timezone.now().astimezone(MOSCOW).date()>cfg.ends_on): return render(request,'game/play.html',{'finished':True,'mode':mode})
        photos=Photo.objects.filter(mode=mode,published=True,day=today)
    else: photos=Photo.objects.filter(mode=mode,published=True)
    photo_list=list(photos.order_by('order'))
    count=len(photo_list)
    guesses={g.photo_id:g for g in Guess.objects.filter(player=request.user,photo__in=photo_list)}
    photo_states=[{'photo':p,'guess':guesses.get(p.id)} for p in photo_list]
    asked=request.GET.get('photo'); requested=get_object_or_404(photos,pk=asked) if asked else None
    if requested and requested.id in guesses:
        return render(request,'game/result.html',{'guess':guesses[requested.id],'photo':requested,'mode':mode,'readonly':True,'photo_states':photo_states,'good_threshold':GOOD_SCORE_THRESHOLD,'day':today,'days_total':cfg.days_total,'done':len(guesses)})
    selected=requested or next((p for p in photo_list if p.id not in guesses),None)
    if selected and (not selected.image or selected.latitude is None or selected.longitude is None):
        messages.warning(request,'Эта фотография пока не подготовлена администратором.')
        selected=None
    # Once every available photo has an answer, keep the player on the first result.
    if selected is None and photo_list and len(guesses)==len(photo_list):
        selected=photo_list[0]
        return render(request,'game/result.html',{'guess':guesses[selected.id],'photo':selected,'mode':mode,'readonly':True,'photo_states':photo_states,'good_threshold':GOOD_SCORE_THRESHOLD,'day':today,'days_total':cfg.days_total,'done':len(guesses)})
    done=len(guesses); today_score=sum(g.score for g in guesses.values())
    return render(request,'game/play.html',{'mode':mode,'photo':selected,'photos':photo_list,'guesses':guesses,'done':done,'count':count,'today_score':today_score,'total':sum(Guess.objects.filter(player=request.user,photo__mode='main').values_list('score',flat=True)),'good_threshold':GOOD_SCORE_THRESHOLD,'day':today,'days_total':cfg.days_total,'photo_states':photo_states})

@login_required
def guess(request,mode,photo_id):
    if request.method!='POST': raise Http404
    photo=get_object_or_404(Photo,pk=photo_id,mode=mode,published=True); cfg=GameConfig.current()
    if not photo.image or photo.latitude is None or photo.longitude is None: return JsonResponse({'error':'Фотография пока не подготовлена: правильные координаты не заданы.'},status=409)
    if mode=='warmup' and cfg.started_at and cfg.started_at<=timezone.now(): return JsonResponse({'error':'Разминка завершена. Основная игра уже началась.'},status=400)
    if mode=='main':
        now=timezone.now().astimezone(MOSCOW); day=current_day(cfg)
        if not cfg.started_at or cfg.started_at>timezone.now() or photo.day!=day or (cfg.ends_on and now.date()>cfg.ends_on): return JsonResponse({'error':'Раунд сейчас недоступен.'},status=400)
    try:
        raw_lat=request.POST.get('latitude','').strip(); raw_lon=request.POST.get('longitude','').strip()
        if not raw_lat or not raw_lon: raise ValueError
        lat=float(raw_lat); lon=float(raw_lon)
        if not math.isfinite(lat) or not math.isfinite(lon): raise ValueError
    except (ValueError,AttributeError): return JsonResponse({'error':'Выберите точку на карте: координаты должны быть числами.'},status=400)
    if not (-90<=lat<=90 and -180<=lon<=180): return JsonResponse({'error':'Координаты вне диапазона.'},status=400)
    with transaction.atomic():
        if Guess.objects.filter(player=request.user,photo=photo).exists(): return redirect(f'/play/{mode}/?photo={photo.id}')
        km=distance_km(lat,lon,photo.latitude,photo.longitude); score=score_for_distance(km,cfg.decay_km)
        try: answer=Guess.objects.create(player=request.user,photo=photo,latitude=lat,longitude=lon,distance_km=km,score=score)
        except IntegrityError: return redirect(f'/play/{mode}/?photo={photo.id}')
    round_photos=Photo.objects.filter(mode=mode,published=True,day=photo.day if mode=='main' else 1).order_by('order')
    guesses={g.photo_id:g for g in Guess.objects.filter(player=request.user,photo__in=round_photos)}
    return render(request,'game/result.html',{'guess':answer,'photo':photo,'mode':mode,'photo_states':[{'photo':p,'guess':guesses.get(p.id)} for p in round_photos],'good_threshold':GOOD_SCORE_THRESHOLD,'day':current_day(cfg),'days_total':cfg.days_total,'done':len(guesses)})

@login_required
def leaderboard(request,mode=None):
    if mode not in (None,'main','warmup'): raise Http404
    cfg=GameConfig.current()
    mode='main' if cfg.started_at and cfg.started_at<=timezone.now() else 'warmup'
    rows=[]
    for user in User.objects.filter(is_active=True,is_superuser=False).select_related('game_profile'):
        gs=Guess.objects.filter(player=user,photo__mode=mode); rows.append({'user':user,'score':sum(gs.values_list('score',flat=True)),'count':gs.count()})
    rows.sort(key=lambda x:(-x['score'],x['user'].first_name or x['user'].username))
    return render(request,'game/leaderboard.html',{'rows':rows,'mode':mode,'cfg':cfg,'day':current_day(cfg),'days_total':cfg.days_total})
