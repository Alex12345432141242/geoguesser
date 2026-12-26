import * as L from 'leaflet';
import {maplibreGL} from 'https://unpkg.com/@maplibre/maplibre-gl-leaflet@0.1.4/dist/leaflet-maplibre-gl.mjs';

export {L};
const credits='<a href="https://openfreemap.org/">OpenFreeMap</a> · <a href="https://openmaptiles.org/">© OpenMapTiles</a> · Data from <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>';
export function addBasemap(map) {
  const layer=maplibreGL({style:'https://tiles.openfreemap.org/styles/liberty'}).addTo(map);
  if(map.attributionControl) map.attributionControl.addAttribution(credits);
  const renderer=layer.getMaplibreMap();
  let notice=null;
  renderer.on('error',()=>{
    if(notice) return;
    notice=document.createElement('div');
    notice.className='map-load-notice';
    notice.textContent='Не удалось загрузить часть карты. Проверьте соединение.';
    map.getContainer().appendChild(notice);
  });
  renderer.on('idle',()=>{if(notice){notice.remove();notice=null;}});

  return layer;
}
