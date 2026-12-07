"""Локальные данные OSM: ни адреса заявок, ни координаты не уходят в сеть."""
import json
import math
import re
import sqlite3
import unicodedata
from pathlib import Path
import os
import sys

# (запад, юг, восток, север); прямоугольник с запасом вокруг округа и Твери.
BOUNDS = (35.15, 56.32, 36.82, 57.16)


def data_dir():
    if getattr(sys, 'frozen', False):
        return Path(os.environ.get('LOCALAPPDATA', str(Path.home()))) / 'DispatcherPhone' / 'map_data'
    return Path(__file__).resolve().parents[2] / 'map_data'


def norm(value):
    text = unicodedata.normalize('NFKC', str(value or '')).casefold().replace('ё', 'е')
    return ' '.join(re.sub(r'[^\w/\-]+', ' ', text).split())


def locality_key(value):
    return re.sub(r'^(?:поселок городского типа|г|город|д|деревня|с|село|п|пос|поселок|пгт|ст|станция)\s+', '', norm(value))


def street_key(value):
    text = norm(value)
    types = {'ул':'улица','пр-т':'проспект','просп':'проспект','пер':'переулок','ш':'шоссе','наб':'набережная','б-р':'бульвар','пл':'площадь','пр-д':'проезд','туп':'тупик','мкр':'микрорайон'}
    words = [types.get(w,w) for w in text.split()]
    street_types = set(types.values())
    if len(words)>1 and words[-1] in street_types:
        words.insert(0, words.pop())
    if words and words[0]=='улица':
        words.pop(0)
    return ' '.join(words)


def house_key(value):
    text = norm(value)
    text = re.sub(r'^(?:д|дом)\s+', '', text)
    text = re.sub(r'\bкорпус\b|\bкорп\b|\bк\b', 'к', text)
    text = re.sub(r'\bстроение\b|\bстр\b', 'стр', text)
    return text.replace(' ', '')


def parse_address(address):
    """Строгий формат: населённый пункт, улица, дом; или деревня, дом."""
    parts = [p.strip() for p in re.split(r'[,;]', str(address or '')) if p.strip()]
    parts = [p for p in parts if not re.fullmatch(r'\d{6}',p) and not re.search(r'\b(?:россия|тверская область|тверская обл\.?|калининский район|калининский р-н|калининский муниципальный округ|калининский округ|калининский м\.?\s*о\.?)\b',p,re.I)]
    # Квартиру/офис не используем: метка только на здание.
    while parts and re.match(r'^\s*(?:кв\.?|квартира|офис|подъезд)\s*\d',parts[-1],re.I):
        parts.pop()
    if len(parts) < 2:
        return None
    # Поддержка «Тверь, ул. X, д. 5, корп. 2».
    suffix = ''
    if re.match(r'^(?:корпус|корп\.?|к\.?|строение|стр\.?)\s*\d',parts[-1],re.I):
        suffix = ' '+parts.pop()
    if len(parts)<2:
        return None
    last = parts[-1]
    match = re.fullmatch(r'(?:д(?:ом)?\.?\s*)?(\d+[\w/\-]*(?:\s+(?:к(?:орп(?:ус)?)?\.?|стр(?:оение)?\.?)\s*\d+[\w/\-]*)?)',last,re.I)
    if match:
        number = match.group(1)+suffix
        parts.pop()
    else:
        match = re.fullmatch(r'(.+?)\s+(?:д(?:ом)?\.?\s*)?(\d+[\w/\-]*(?:\s+(?:к(?:орп(?:ус)?)?\.?|стр(?:оение)?\.?)\s*\d+[\w/\-]*)?)',last,re.I)
        if not match:
            return None
        parts[-1] = match.group(1)
        number = match.group(2)+suffix
    if len(parts)==1:
        # «деревня Медное, дом 5»; либо улица без населённого пункта — не угадываем.
        if not re.match(r'^(?:г(?:ород)?|д(?:еревня)?|с(?:ело)?|п(?:ос(?:елок)?)?|пгт)\.?\s+',parts[0],re.I) and not (len(str(address).split(',')) >= 2 and not re.match(r'^(?:ул(?:ица)?|пер(?:еулок)?|проспект|пр-т|шоссе|наб(?:ережная)?|проезд|площадь)\b', parts[0], re.I)):
            return None
        return locality_key(parts[0]), '', house_key(number)
    if len(parts)!=2:
        return None
    return locality_key(parts[0]), street_key(parts[1]), house_key(number)


def distance_m(a,b):
    return 111_000 * math.hypot(a[0]-b[0], (a[1]-b[1])*math.cos(math.radians(a[0])))


class OfflineData:
    def __init__(self,path):
        self.db = sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro', uri=True)
        self.db.execute('SELECT 1 FROM addresses LIMIT 1').fetchone()
        self.db.execute('SELECT 1 FROM spatial LIMIT 1').fetchone()
        self.cache = {}
        self.zoom_index = self.db.execute("SELECT 1 FROM sqlite_master WHERE type='index' AND name='feature_zoom_idx'").fetchone() is not None

    def locate(self, address):
        if address in self.cache:
            return self.cache[address]
        key = parse_address(address)
        point = None
        if key and key[0] and key[2]:
            rows = self.db.execute('SELECT lat,lon FROM addresses WHERE locality=? AND street=? AND house=?',key).fetchall()
            # Не выбираем случайный дом при нескольких разнесённых совпадениях.
            if rows and all(distance_m(rows[0],p)<=35 for p in rows[1:]):
                point = list(rows[0])
        if len(self.cache)>10000:
            self.cache.clear()
        self.cache[address] = point
        return point

    def suggest(self, query, limit=12):
        """Suggestions are canonical addresses from the same DB as locate()."""
        text = norm(query)
        text = re.sub(r'(?<=\d)\s+(?:корпус|корп|к|строение|стр)\s+(?=\d)', lambda m: 'стр' if 'стр' in m.group() else 'к', text)
        aliases = {'наб':'набережная','пер':'переулок','пр-т':'проспект','просп':'проспект','ш':'шоссе','пл':'площадь','б-р':'бульвар','пр-д':'проезд'}
        tokens = [aliases.get(t,t) for t in text.split() if t not in {
            'г','город','ул','улица','д','дом','деревня','с','село','п','пос','поселок','пгт',
            'тверская','область','обл','калининский','район','округ','корп','корпус','к','стр','строение',
            'россия'
        }]
        if len(text)<3 or not tokens:
            return []
        # Avoid unbounded work on very long pasted text.
        tokens = tokens[:10]
        conditions, params = [], []
        for token in tokens:
            if token[0].isdigit():
                conditions.append("(house LIKE ? OR (' ' || street) LIKE ? OR (' ' || locality) LIKE ?)")
                params.extend((token+'%', '% '+token+'%', '% '+token+'%'))
            else:
                conditions.append("(instr(locality,?)>0 OR instr(street,?)>0 OR instr(house,?)>0)")
                params.extend((token, token, token))
        sql = ('SELECT DISTINCT locality,street,house FROM addresses WHERE '+ ' AND '.join(conditions)
               +' ORDER BY CASE WHEN locality=? THEN 0 WHEN locality LIKE ? THEN 1 ELSE 2 END, locality, street, length(house), house LIMIT ?')
        params += [tokens[0], tokens[0]+'%', max(1,min(int(limit),30))]
        def display(value):
            return ' '.join(word[:1].upper()+word[1:] for word in value.split())
        return [', '.join([display(city)] + ([display(street)] if street else []) + ['д. '+house])
                for city, street, house in self.db.execute(sql, params) if city and house]

    def features(self, west,south,east,north,zoom):
        west,south,east,north = max(west,BOUNDS[0]),max(south,BOUNDS[1]),min(east,BOUNDS[2]),min(north,BOUNDS[3])
        if west>east or south>north:
            return {'type':'FeatureCollection','features':[], 'limited':False}
        # At a regional zoom, reading the small low-zoom index avoids scanning
        # every building in the rectangle. At street zoom, drive from the R-tree.
        if zoom <= 12 and self.zoom_index:
            source = 'features f INDEXED BY feature_zoom_idx CROSS JOIN spatial s ON s.id=f.id'
        else:
            source = 'spatial s CROSS JOIN features f ON f.id=s.id'
        rows = self.db.execute(f'''SELECT f.kind,f.name,f.geometry FROM {source}
            WHERE s.minx<=? AND s.maxx>=? AND s.miny<=? AND s.maxy>=? AND f.minzoom<=?
            ORDER BY f.minzoom, f.id LIMIT 6501''', (east, west, north, south, zoom)).fetchall()
        return {'type':'FeatureCollection','features':[{'type':'Feature','geometry':json.loads(g),'properties':{'kind':k,'name':n}} for k,n,g in rows[:6500]],'limited':len(rows)>6500}
