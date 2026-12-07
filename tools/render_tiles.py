"""Generate XYZ PNG tiles offline from the existing map SQLite database."""
import argparse
import json
import math
import os
from pathlib import Path
import shutil
import sqlite3
import time
from collections import defaultdict
from PIL import Image, ImageChops, ImageDraw, ImageFont
from shapely.geometry import shape, Point
from shapely import clip_by_rect

ROOT = Path(__file__).resolve().parents[1]
BOUNDS = (35.15, 56.32, 36.82, 57.16)
SIZE = 256
META = 8
BUFFER = 64
BG = '#f2efe8'
LAYERS = ('green','water','building','river','rail','path','road','major_road','place')
COLORS = {'green':'#dce8cf','water':'#a7cde4','building':'#d7c6b8','river':'#82b8d5','rail':'#8c8d88','path':'#c3af92','road':'#ffffff','major_road':'#e4ae65','place':'#556054'}


def project(lon,lat,z):
    s=SIZE*2**z
    return (lon+180)*s/360, (1-math.asinh(math.tan(math.radians(lat)))/math.pi)*s/2


def unproject(x,y,z):
    s=SIZE*2**z
    return x*360/s-180, math.degrees(math.atan(math.sinh(math.pi*(1-2*y/s))))


def extent(bounds,z):
    w,s,e,n=bounds; a,b=project(w,n,z); c,d=project(e,s,z)
    return math.floor(a/SIZE), math.floor(b/SIZE), math.floor(c/SIZE), math.floor(d/SIZE)


def all_tiles(bounds,z):
    x0,y0,x1,y1=extent(bounds,z)
    return {(x,y) for x in range(x0,x1+1) for y in range(y0,y1+1)}


def detailed_tiles(db,bounds,z):
    x0,y0,x1,y1=extent(bounds,z); result=set()
    # High detail near streets, buildings and inhabited places; elsewhere use lower-zoom tiles.
    rows=db.execute("""SELECT s.minx,s.miny,s.maxx,s.maxy FROM features f JOIN spatial s ON s.id=f.id
       WHERE f.kind IN ('building','road','major_road','path','place','rail') AND f.minzoom<=?""",(z,))
    for w,s,e,n in rows:
        a,b,c,d=extent((max(w,bounds[0]),max(s,bounds[1]),min(e,bounds[2]),min(n,bounds[3])),z)
        for x in range(max(a,x0),min(c,x1)+1):
            for y in range(max(b,y0),min(d,y1)+1): result.add((x,y))
    return result


def fonts():
    candidates=[Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts'/'arial.ttf',Path('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf')]
    for p in candidates:
        if p.is_file(): return {n:ImageFont.truetype(str(p),n) for n in (10,11,12,13)}
    try:return {n:ImageFont.truetype('DejaVuSans.ttf',n) for n in (10,11,12,13)}
    except OSError:raise RuntimeError('Не найден шрифт с кириллицей (Arial или DejaVu Sans).')


def parts(g,kind):
    if g.is_empty:return
    if g.geom_type==kind:yield g
    elif hasattr(g,'geoms'):
        for p in g.geoms:yield from parts(p,kind)


def render_meta(db,z,mx,my,fontset):
    side=META*SIZE+2*BUFFER; ox=mx*SIZE-BUFFER; oy=my*SIZE-BUFFER
    w,n=unproject(ox,oy,z);e,s=unproject(ox+side,oy+side,z)
    image=Image.new('RGB',(side,side),BG);draw=ImageDraw.Draw(image)
    groups=defaultdict(list)
    # Include regional roads and water even in the initial overview.
    rows=db.execute('''SELECT f.kind,f.name,f.geometry FROM spatial s JOIN features f ON f.id=s.id
      WHERE s.minx<=? AND s.maxx>=? AND s.miny<=? AND s.maxy>=?
      AND (f.minzoom<=? OR (?<=10 AND f.kind IN ('major_road','water','river') AND f.minzoom<=10))
      ORDER BY f.id''',(e,w,n,s,z,z))
    tol=(e-w)/side*.4
    for k,name,raw in rows:
        if k not in COLORS:continue
        g=shape(json.loads(raw))
        if g.is_empty:continue
        # Crop large features before converting coordinates to pixels.
        try:g=clip_by_rect(g,w,s,e,n)
        except Exception:continue
        if g.is_empty:continue
        if z<=15 and k!='place':g=g.simplify(tol,preserve_topology=True)
        if not g.is_empty:groups[k].append((name,g))
    def xy(p):
        a,b=project(p[0],p[1],z);return (round(a-ox),round(b-oy))
    def line(g,color,width):
        for p in parts(g,'LineString'):
            coords=[xy(c) for c in p.coords]
            if len(coords)>1:draw.line(coords,fill=color,width=width,joint='curve')
    def poly(g,color,outline=None):
        for p in parts(g,'Polygon'):
            shell=[xy(c) for c in p.exterior.coords]
            if len(shell)<3:continue
            if not p.interiors:draw.polygon(shell,fill=color,outline=outline);continue
            x0=max(0,min(a for a,b in shell));x1=min(side-1,max(a for a,b in shell));y0=max(0,min(b for a,b in shell));y1=min(side-1,max(b for a,b in shell))
            if x1<x0 or y1<y0:continue
            mask=Image.new('L',(x1-x0+1,y1-y0+1));md=ImageDraw.Draw(mask)
            md.polygon([(a-x0,b-y0) for a,b in shell],fill=255)
            for ring in p.interiors:md.polygon([(a-x0,b-y0) for a,b in map(xy,ring.coords)],fill=0)
            image.paste(color,(x0,y0,x1+1,y1+1),mask)
            if outline:draw.line(shell,fill=outline,width=1)
    for k in LAYERS:
        for name,g in groups[k]:
            if k in ('green','water','building'):poly(g,COLORS[k],'#b8a99d' if k=='building' else None)
            elif k=='place':
                for p in parts(g,'Point'):
                    x,y=xy((p.x,p.y));draw.ellipse((x-2,y-2,x+2,y+2),fill=COLORS[k])
            else:
                width= {'river':2,'rail':1,'path':1,'road':3,'major_road':4}[k]
                if k in ('road','major_road') and z>=15:line(g,'#d7cbbd',width+2)
                line(g,COLORS[k],width)
    occupied=set()
    def label(name,g,k):
        if not name:return
        if k=='place':p=g.representative_point()
        elif k=='building':p=g.representative_point()
        else:
            lines=list(parts(g,'LineString'))
            if not lines:return
            p=max(lines,key=lambda l:l.length).interpolate(.5,normalized=True)
        x,y=xy((p.x,p.y));font=fontset[13 if k=='place' else 10 if k=='building' else 11]
        if not 0<=x<side or not 0<=y<side:return
        if k=='place':x+=5;y-=5
        anchor='lm' if k=='place' else 'mm'
        l,t,r,b=draw.textbbox((x,y),name,font=font,anchor=anchor,stroke_width=2)
        cells={(a,b0) for a in range((l-3)//16,(r+3)//16+1) for b0 in range((t-2)//16,(b+2)//16+1)}
        if occupied.intersection(cells):return
        occupied.update(cells);draw.text((x,y),name,font=font,anchor=anchor,fill='#3b443e',stroke_width=2,stroke_fill='#f8f6f0')
    for k in ('place','major_road','road','river','building'):
        if k=='building' and z<17:continue
        if k not in ('place','building') and z<15:continue
        for name,g in groups[k]:label(name,g,k)
    return image


def build(db_path,out,bounds=BOUNDS,maxzoom=17,fullzoom=14):
    fontset=fonts();out.mkdir(parents=True,exist_ok=True);start=time.monotonic();manifest={};total=0
    db=sqlite3.connect(db_path.resolve().as_uri()+'?mode=ro',uri=True)
    try:
        if not db.execute('SELECT 1 FROM features LIMIT 1').fetchone():raise RuntimeError('База карты пуста')
        for z in range(8,maxzoom+1):
            wanted=all_tiles(bounds,z) if z<=fullzoom else detailed_tiles(db,bounds,z)
            groups=defaultdict(list)
            for x,y in sorted(wanted):groups[x//META*META,y//META*META].append((x,y))
            print(f'Масштаб {z}: {len(wanted):,} тайлов, {len(groups):,} блоков',flush=True)
            keys=[];blank=Image.new('RGB',(SIZE,SIZE),BG)
            for i,((mx,my),tiles) in enumerate(groups.items(),1):
                image=render_meta(db,z,mx,my,fontset)
                for x,y in tiles:
                    a=(x-mx)*SIZE+BUFFER;b=(y-my)*SIZE+BUFFER
                    tile=image.crop((a,b,a+SIZE,b+SIZE))
                    # No PNG for an empty detailed tile: use the parent tile instead.
                    if ImageChops.difference(tile,blank).getbbox() is None:continue
                    path=out/str(z)/str(x)/f'{y}.png';path.parent.mkdir(parents=True,exist_ok=True)
                    tile.save(path,compress_level=3);keys.append(x*2**z+y)
                if i%50==0:print(f'  {i}/{len(groups)} блоков',flush=True)
            manifest[str(z)]=sorted(keys);total+=len(keys)
            print(f'  Сохранено: {len(keys):,}',flush=True)
        if not total:raise RuntimeError('Ни одного непустого тайла')
        (out/'manifest.js').write_text('window.DISPATCHER_TILES='+json.dumps({'maxZoom':maxzoom,'levels':manifest},separators=(',',':'))+';\n',encoding='utf-8')
        print(f'Готово: {total:,} PNG, {time.monotonic()-start:.1f} с.',flush=True)
    finally:db.close()


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--max-zoom',type=int,choices=range(14,18),default=17);args=parser.parse_args()
    folder=ROOT/'map_data';db=folder/'offline_map.sqlite';dest=folder/'tiles';stage=folder/'tiles_build';old=folder/'tiles_previous'
    if not db.is_file():raise SystemExit('Не найдена '+str(db)+'; сначала подготовьте локальную карту.')
    if old.exists():
        if not dest.exists():old.rename(dest)
        else:shutil.rmtree(old)
    if stage.exists():shutil.rmtree(stage)
    build(db,stage,maxzoom=args.max_zoom)
    if dest.exists():dest.rename(old)
    try:stage.rename(dest)
    except OSError:
        if old.exists() and not dest.exists():old.rename(dest)
        raise
    if old.exists():shutil.rmtree(old)
    print('Тайлы готовы. Запустите Диспетчер 24.',flush=True)

if __name__=='__main__':main()
