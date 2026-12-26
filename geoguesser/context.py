from django.conf import settings
def public_map_config(request):
    return {'CARTO_API_KEY':settings.CARTO_API_KEY}
