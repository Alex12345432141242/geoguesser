import math
from PIL import Image

def _dms(value, ref):
    parts=[float(x[0])/float(x[1]) for x in value]
    degrees=parts[0]+parts[1]/60+parts[2]/3600
    return -degrees if ref in ('S','W') else degrees

def extract_gps(image):
    try:
        image.open('rb'); exif=Image.open(image).getexif(); gps=exif.get_ifd(34853)
        lat,lon=gps.get(2),gps.get(4)
        if lat and lon: return _dms(lat,gps[1]),_dms(lon,gps[3])
    except (OSError,ValueError,TypeError,KeyError,ZeroDivisionError): pass
    return None

def distance_km(lat1,lon1,lat2,lon2):
    if None in (lat1,lon1,lat2,lon2): raise ValueError('Координаты должны быть заданы.')
    r=6371.0088; p1,p2=map(math.radians,(lat1,lat2)); dp=math.radians(lat2-lat1); dl=math.radians(lon2-lon1)
    a=math.sin(dp/2)**2+math.cos(p1)*math.cos(p2)*math.sin(dl/2)**2
    return 2*r*math.asin(math.sqrt(min(1,a)))

def score_for_distance(km,decay_km=1800):
    if km<=1: return 5000
    return max(0,min(5000,round(5000*math.exp(-(km-1)/decay_km))))
