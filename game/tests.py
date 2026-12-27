import io
from datetime import timedelta
from zoneinfo import ZoneInfo
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, Client
from django.utils import timezone
from PIL import Image
from .models import GameConfig, Photo, Guess, PlayerProfile
from .utils import distance_km, score_for_distance, extract_gps


def image_upload(name='photo.jpg', size=(32,24), fmt='JPEG'):
    data=io.BytesIO(); Image.new('RGB',size,'#6a8c7c').save(data,fmt)
    return SimpleUploadedFile(name,data.getvalue(),content_type='image/jpeg' if fmt=='JPEG' else 'image/png')

class ScoringTests(TestCase):
    def test_distance_and_scores(self):
        self.assertAlmostEqual(distance_km(0,0,0,1),111.195,places=1)
        self.assertEqual(score_for_distance(1),5000); self.assertEqual(score_for_distance(0),5000)
        self.assertGreater(score_for_distance(100),score_for_distance(1000)); self.assertEqual(score_for_distance(100000),0)
    def test_missing_coordinates_rejected_by_distance(self):
        with self.assertRaises(ValueError): distance_km(0,0,None,None)
    def test_no_exif_is_supported(self):
        self.assertIsNone(extract_gps(image_upload()))

class GameFlowTests(TestCase):
    def setUp(self):
        self.player=User.objects.create_user(username='alex',first_name='Алекс')
        today=timezone.now().astimezone(ZoneInfo('Europe/Moscow')).date()
        self.cfg=GameConfig.objects.create(started_at=timezone.now().astimezone(ZoneInfo('Europe/Moscow')).replace(hour=0,minute=0,second=0,microsecond=0),ends_on=today+timedelta(days=6))
        self.photo=Photo.objects.create(mode='main',image=image_upload(),latitude=55,longitude=37,day=1,order=1,published=True)
        self.client=Client(); self.client.force_login(self.player)
    def test_guess_persists_and_repeat_is_readonly(self):
        r=self.client.post(f'/guess/main/{self.photo.id}/',{'latitude':'55','longitude':'37'})
        self.assertEqual(r.status_code,200); self.assertContains(r,'data-answer-lat="55.0"'); self.assertEqual(Guess.objects.count(),1); self.assertEqual(Guess.objects.get().score,5000)
        r=self.client.post(f'/guess/main/{self.photo.id}/',{'latitude':'0','longitude':'0'})
        self.assertEqual(r.status_code,302); self.assertEqual(Guess.objects.count(),1)
    def test_bad_or_missing_player_coordinates(self):
        for coords in ({},{'latitude':'hello','longitude':'0'},{'latitude':'nan','longitude':'0'},{'latitude':'91','longitude':'0'},{'latitude':'0','longitude':'181'}):
            r=self.client.post(f'/guess/main/{self.photo.id}/',coords); self.assertEqual(r.status_code,400)
        self.assertEqual(Guess.objects.count(),0)
    def test_unprepared_photo_never_creates_guess(self):
        draft=Photo.objects.create(mode='main',image=image_upload(),day=1,order=2,published=False)
        draft.published=True; draft.save() # simulate legacy/bypassed admin data
        r=self.client.post(f'/guess/main/{draft.id}/',{'latitude':'55','longitude':'37'})
        self.assertEqual(r.status_code,409); self.assertEqual(Guess.objects.filter(photo=draft).count(),0)
    def test_main_game_waits_for_start(self):
        self.cfg.started_at=timezone.now()+timedelta(days=1); self.cfg.save()
        r=self.client.get('/play/main/'); self.assertContains(r,'ещё не началась')
        r=self.client.post(f'/guess/main/{self.photo.id}/',{'latitude':'55','longitude':'37'}); self.assertEqual(r.status_code,400)
    def test_future_day_is_unavailable(self):
        future=Photo.objects.create(mode='main',image=image_upload(),latitude=55,longitude=37,day=2,order=1,published=True)
        r=self.client.post(f'/guess/main/{future.id}/',{'latitude':'55','longitude':'37'})
        self.assertEqual(r.status_code,400); self.assertFalse(Guess.objects.filter(photo=future).exists())
    def test_selection_session_and_coordinate_privacy(self):
        self.client.logout(); self.client.post(f'/select/{self.player.id}/')
        self.assertRedirects(self.client.get('/hub/'),'/play/main/')
        r=self.client.get('/play/main/'); self.assertNotContains(r,'data-answer-lat'); self.assertNotContains(r,'55.0')
    def test_warmup_and_main_scores_are_separate(self):
        self.cfg.started_at=None; self.cfg.save(update_fields=['started_at'])
        warm=Photo.objects.create(mode='warmup',image=image_upload(),latitude=55,longitude=37,day=1,order=1,published=True)
        self.client.post(f'/guess/warmup/{warm.id}/',{'latitude':'55','longitude':'37'})
        self.assertEqual(Guess.objects.filter(photo__mode='warmup').count(),1)
        self.assertEqual(Guess.objects.filter(photo__mode='main').count(),0)
    def test_leaderboard_switches_automatically_and_separates_modes(self):
        warm=Photo.objects.create(mode='warmup',image=image_upload(),latitude=55,longitude=37,day=1,order=1,published=True)
        Guess.objects.create(player=self.player,photo=warm,latitude=55,longitude=37,distance_km=0,score=5000)
        r=self.client.get('/leaderboard/?mode=warmup')
        self.assertContains(r,'Лидерборд основной игры'); self.assertNotContains(r,'Лидерборд разминки')
        main=Photo.objects.get(mode='main')
        Guess.objects.create(player=self.player,photo=main,latitude=55,longitude=37,distance_km=100,score=123)
        self.cfg.started_at=None; self.cfg.scheduled_start=timezone.now()+timedelta(days=1); self.cfg.save()
        r=self.client.get('/leaderboard/')
        self.assertContains(r,'Лидерборд разминки'); self.assertContains(r,'<strong>5000</strong>')
        self.cfg.started_at=timezone.now()-timedelta(days=1); self.cfg.save(update_fields=['started_at'])
        r=self.client.get('/leaderboard/')
        self.assertContains(r,'Лидерборд основной игры'); self.assertContains(r,'<strong>123</strong>')
    def test_active_config_is_chosen_over_empty_duplicate(self):
        empty=GameConfig.objects.create()
        self.assertEqual(GameConfig.current().pk,self.cfg.pk)
    def test_different_photo_count_for_day_is_used(self):
        Photo.objects.create(mode='main',image=image_upload(),latitude=54,longitude=36,day=1,order=2,published=True)
        Photo.objects.create(mode='main',image=image_upload(),latitude=53,longitude=35,day=1,order=3,published=True)
        r=self.client.get('/play/main/')
        self.assertContains(r,'День 1 из 7')
        self.assertContains(r,'Фото 1 <small>/ 3</small>')
    def test_warmup_closes_after_main_start(self):
        r=self.client.get('/play/warmup/')
        self.assertRedirects(r,'/play/main/')
    def test_winter_decoration_and_ranking_render(self):
        home=self.client.get('/')
        self.assertContains(home,'class="winter-tree"')
        self.assertContains(home,'class="tree-snow"')
        ranking=self.client.get('/leaderboard/')
        self.assertContains(ranking,'rank-1')
        self.assertContains(ranking,'fa-crown')
        self.assertContains(self.client.get('/profile/'),'profile-avatar')

    def test_avatar_can_be_changed_from_profile_page(self):
        self.client.post('/profile/',{'name':'Alex New','avatar':image_upload('face.jpg')})
        self.player.refresh_from_db(); profile=PlayerProfile.objects.get(user=self.player)
        self.assertEqual(self.player.first_name,'Alex New'); self.assertTrue(profile.avatar.name.startswith('avatars/'))
        self.assertContains(self.client.get('/profile/'),'Удалить текущую фотографию')
    def test_result_screen_keeps_photo_navigation_and_map(self):
        Photo.objects.create(mode='main',image=image_upload(),latitude=54,longitude=36,day=1,order=2,published=True)
        r=self.client.post(f'/guess/main/{self.photo.id}/',{'latitude':'55','longitude':'37'})
        self.assertContains(r,'result-nav'); self.assertContains(r,'href="/play/main/?photo=')
        self.assertContains(r,'id="result-map"'); self.assertContains(r,'class="result-photo"')
        self.assertContains(r,'Пройдено 1 из 2 заданий')
        # On the last answer of the round the landing view opens a result, not a completion screen.
        self.client.post(f'/guess/main/{Photo.objects.get(order=2).id}/',{'latitude':'54','longitude':'36'})
        complete=self.client.get('/play/main/')
        self.assertContains(complete,'result-nav'); self.assertNotContains(complete,'Раунд пройден')
        self.assertContains(complete,'Пройдено 2 из 2 заданий')
    def test_optimized_photos_keep_full_aspect_ratio(self):
        wide=image_upload('wide.jpg',size=(2400,600))
        photo=Photo.objects.create(mode='warmup',image=wide,latitude=0,longitude=0,order=1,published=True)
        with Image.open(photo.display_image.open('rb')) as optimized:
            self.assertAlmostEqual(optimized.width/optimized.height,4.0,places=1)
        portrait=Photo.objects.create(mode='warmup',image=image_upload('portrait.jpg',size=(600,2400)),latitude=1,longitude=1,order=2,published=True)
        with Image.open(portrait.display_image.open('rb')) as optimized:
            self.assertAlmostEqual(optimized.width/optimized.height,0.25,places=1)
        from pathlib import Path
        css=Path(__file__).parent/'static/game/style.css'
        self.assertIn('object-fit:contain',css.read_text())
    def test_photo_requires_coordinates_when_published(self):
        photo=Photo(mode='main',image=image_upload(),published=True)
        with self.assertRaises(ValidationError): photo.full_clean()
