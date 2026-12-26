from django.contrib import admin
from django.urls import path
from django.conf import settings
from django.conf.urls.static import static
from game import views
urlpatterns=[path('admin/',admin.site.urls),path('',views.home,name='home'),path('select/<int:user_id>/',views.select_player,name='select_player'),path('logout/',views.logout_player,name='logout'),path('hub/',views.hub,name='hub'),path('profile/',views.profile,name='profile'),path('play/<str:mode>/',views.play,name='play'),path('guess/<str:mode>/<int:photo_id>/',views.guess,name='guess'),path('leaderboard/',views.leaderboard,name='leaderboard'),path('leaderboard/<str:mode>/',views.leaderboard,name='leaderboard_mode')]
if settings.DEBUG: urlpatterns+=static(settings.MEDIA_URL,document_root=settings.MEDIA_ROOT)
