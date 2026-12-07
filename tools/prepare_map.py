"""Одноразовая загрузка и построение локальных картографических данных."""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import shutil
import sqlite3
import sys
import urllib.request

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from app.windows.offline_geocoder import BOUNDS, locality_key, street_key, house_key, norm
import osmium
from shapely.geometry import Point, LineString, Polygon, shape, box, mapping
from shapely import make_valid
from shapely.strtree import STRtree

URL='https://geo2day.com/russia/central_federal_district/tver_oblast.pbf'
ASSETS={
 'leaflet.js':'20nQCchB9co0qIjJZRGuk2/Z9VM+kNiyxNV1lvTlZBo=',
 'leaflet.css':'p4NxAoJBhIIN+hmNHrzRCf9tD/miZyoHS5obTRR9BMY=',
}
DIR=ROOT/'map_data'
CLIP=box(*BOUNDS)


def download(url,path,expected=None):
    if path.exists() and path.stat().st_size>0:
        if expected is None or base64.b64encode(hashlib.sha256(path.read_bytes()).digest()).decode()==expected:
            print('Уже скачано:',path.name,flush=True);return
    tmp=path.with_suffix(path.suffix+'.part')
    print('Загрузка:',url,flush=True)
    with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'Dispatcher24MapData/1.1'}),timeout=120) as src, tmp.open('wb') as dst:
        shutil.copyfileobj(src,dst)
    if expected and base64.b64encode(hashlib.sha256(tmp.read_bytes()).digest()).decode()!=expected:
        tmp.unlink();raise RuntimeError('Контрольная сумма не совпала: '+path.name)
    tmp.replace(path)


def norm_city(name):return norm(name)
def tags(o): return dict(o.tags)
def inside(p): return BOUNDS[0]<=p.x<=BOUNDS[2] and BOUNDS[1]<=p.y<=BOUNDS[3]
def coords(w): return [(n.lon,n.lat) for n in w.nodes if n.location.valid()]


class Builder(osmium.SimpleHandler):
    def __init__(self,db):
        super().__init__();self.db=db;self.n=0;self.areas=[];self.pending=[];self.address_count=0;self.factory=osmium.geom.GeoJSONFactory()

    def feature(self,geom,kind,name='',zoom=10):
        if geom.is_empty or not geom.intersects(CLIP): return
        geom=geom.intersection(CLIP)
        if geom.is_empty: return
        if kind!='building': geom=geom.simplify(0.00002,preserve_topology=True)
        if geom.is_empty: return
        self.n+=1; x1,y1,x2,y2=geom.bounds
        self.db.execute('INSERT INTO features VALUES(?,?,?,?,?)',(self.n,kind,name,zoom,json.dumps(mapping(geom),ensure_ascii=False,separators=(',',':'))))
        self.db.execute('INSERT INTO spatial VALUES(?,?,?,?,?)',(self.n,x1,x2,y1,y2))
        if self.n%10000==0: print('Объектов карты:',self.n,flush=True)

    def address(self,t,p):
        if not inside(p) or not t.get('addr:housenumber'): return
        street=t.get('addr:street',''); house=t['addr:housenumber']
        city=(t.get('addr:place') if not street else None) or t.get('addr:village') or t.get('addr:hamlet') or t.get('addr:city') or t.get('addr:place') or ''
        if ';' in house: return
        self.pending.append((city,street,house,p.x,p.y))

    def node(self,n):
        if not n.location.valid(): return
        p=Point(n.lon,n.lat)
        if not inside(p): return
        t=tags(n);self.address(t,p)
        if t.get('place') in ('city','town','village','hamlet','suburb') and t.get('name'):
            self.feature(p,'place',t.get('name:ru',t['name']), {'city':8,'town':10,'village':11,'hamlet':13,'suburb':13}[t['place']])

    def way(self,w):
        t=tags(w)
        h=t.get('highway'); water=t.get('waterway'); railway=t.get('railway')
        if not (h or water or railway): return
        if any(not n.location.valid() for n in w.nodes): return
        c=coords(w)
        if len(c)<2: return
        if not (max(x for x,y in c)>=BOUNDS[0] and min(x for x,y in c)<=BOUNDS[2] and max(y for x,y in c)>=BOUNDS[1] and min(y for x,y in c)<=BOUNDS[3]):return
        g=LineString(c); name=t.get('name:ru',t.get('name',''))
        if h in ('motorway','trunk','primary','secondary','tertiary','motorway_link','trunk_link','primary_link','secondary_link','tertiary_link'):
            self.feature(g,'major_road',name,9 if h in ('motorway','trunk','primary') else 11)
        elif h in ('residential','unclassified','living_street','service','track','pedestrian'):
            self.feature(g,'road',name,13 if h in ('residential','unclassified','living_street') else 15)
        elif h in ('footway','path','cycleway','steps'):
            self.feature(g,'path',name,16)
        elif water in ('river','canal','stream','ditch'):
            self.feature(g,'river',name,10 if water in ('river','canal') else 14)
        elif railway in ('rail','light_rail'):
            self.feature(g,'rail',name,12)

    def area(self,a):
        t=tags(a);place=t.get('place');name=t.get('name:ru',t.get('name',''))
        boundary=(place in ('city','town','village','hamlet') or (t.get('boundary')=='administrative' and norm_city(name) in ('тверь','городской округ тверь','городской округ город тверь','муниципальное образование город тверь'))) and name
        building=bool(t.get('building') and t.get('building')!='no')
        water=t.get('natural')=='water' or t.get('waterway')=='riverbank' or t.get('landuse')=='reservoir'
        green=t.get('natural')=='wood' or t.get('landuse') in ('forest','grass','meadow') or t.get('leisure')=='park'
        if not (boundary or building or water or green or t.get('addr:housenumber')): return
        try: g=shape(json.loads(self.factory.create_multipolygon(a)))
        except (RuntimeError, ValueError):return
        if g.is_empty or not g.intersects(CLIP):return
        if not g.is_valid: g=make_valid(g)
        if g.is_empty:return
        if boundary:
            self.areas.append(('тверь' if norm_city(name) in ('тверь','городской округ тверь','городской округ город тверь','муниципальное образование город тверь') else locality_key(name),g))
        if t.get('addr:housenumber'):self.address(t,g.representative_point())
        if building: self.feature(g,'building',t.get('addr:housenumber',''),16)
        elif water:self.feature(g,'water','',10 if g.area>0.00003 else 14)
        elif green:self.feature(g,'green','',11 if g.area>0.0001 else 14)

    def finish_addresses(self):
        geoms=[g for _,g in self.areas];tree=STRtree(geoms) if geoms else None
        for city,street,house,x,y in self.pending:
            key=locality_key(city)
            if not key and tree is not None:
                p=Point(x,y);matches=[(geoms[i].area,self.areas[i][0]) for i in tree.query(p) if geoms[i].covers(p)]
                if matches: key=min(matches)[1]
            # Не угадываем населённый пункт по ближайшему селу.
            if key and house_key(house):
                self.db.execute('INSERT INTO addresses VALUES(?,?,?,?,?)',(key,street_key(street),house_key(house),y,x));self.address_count+=1


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--pbf',type=Path,help='Использовать уже скачанный PBF вместо загрузки');args=parser.parse_args()
    DIR.mkdir(exist_ok=True)
    source=args.pbf or DIR/'tver_oblast.pbf'
    if args.pbf is None:download(URL,source)
    for name,digest in ASSETS.items():download('https://unpkg.com/leaflet@1.9.4/dist/'+name,DIR/name,digest)
    download('https://unpkg.com/leaflet@1.9.4/LICENSE',DIR/'LEAFLET-LICENSE.txt')
    tmp=DIR/'offline_map.build.sqlite';tmp.unlink(missing_ok=True)
    db=sqlite3.connect(tmp)
    try:
        db.executescript('''CREATE TABLE features(id INTEGER PRIMARY KEY,kind TEXT,name TEXT,minzoom INTEGER,geometry TEXT);
        CREATE VIRTUAL TABLE spatial USING rtree(id,minx,maxx,miny,maxy);
        CREATE TABLE addresses(locality TEXT,street TEXT,house TEXT,lat REAL,lon REAL);''')
        print('Обработка PBF. Это выполняется один раз.',flush=True)
        b = Builder(db)
        # Read through Python to avoid Unicode-path issues in libosmium on Windows.
        b.apply_buffer(source.read_bytes(), 'pbf', locations=True, idx='flex_mem')
        b.finish_addresses()
        if not b.n or not b.address_count:raise RuntimeError('Нет данных карты или адресов в выбранной области')
        db.execute('CREATE INDEX address_lookup ON addresses(locality,street,house)');db.commit()
        print(f'Готово: {b.n} объектов, {b.address_count} адресных записей.',flush=True)
    finally:db.close()
    tmp.replace(DIR/'offline_map.sqlite');shutil.copyfile(ROOT/'app/windows/offline_map.html',DIR/'index.html')
    print('Карта готова:',DIR,flush=True)

if __name__=='__main__':main()
