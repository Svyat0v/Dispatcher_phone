"""Ручные координаты хранятся отдельно от базы заявок."""
import math
import sqlite3
from contextlib import closing
from app.windows.offline_geocoder import BOUNDS


def valid_point(lat, lon):
    return (math.isfinite(lat) and math.isfinite(lon) and
            BOUNDS[1] <= lat <= BOUNDS[3] and BOUNDS[0] <= lon <= BOUNDS[2])


class ManualPoints:
    def __init__(self, path):
        self.path = path
        self.points = {}
        self.error = False
        try:
            with closing(sqlite3.connect(path)) as db, db:
                db.execute('CREATE TABLE IF NOT EXISTS manual_points (order_id TEXT PRIMARY KEY, address TEXT NOT NULL, created TEXT NOT NULL, lat REAL NOT NULL, lon REAL NOT NULL)')
                self.points = {i: (a, c, [lat, lon]) for i,a,c,lat,lon in db.execute('SELECT order_id,address,created,lat,lon FROM manual_points') if valid_point(lat,lon)}
        except sqlite3.Error:
            self.error = True

    def get(self, order_id, signature):
        item = self.points.get(order_id)
        return item[2] if item and item[:2] == signature else None

    def set(self, order_id, signature, lat, lon):
        if not valid_point(lat, lon):
            return False
        self.points[order_id] = (*signature, [lat,lon])
        try:
            with closing(sqlite3.connect(self.path)) as db, db:
                db.execute('INSERT OR REPLACE INTO manual_points VALUES(?,?,?,?,?)', (order_id,*signature,lat,lon))
            self.error = False
        except sqlite3.Error:
            self.error = True
        return True

    def remove(self, order_id):
        self.points.pop(order_id,None)
        try:
            with closing(sqlite3.connect(self.path)) as db, db:
                db.execute('DELETE FROM manual_points WHERE order_id=?',(order_id,))
            self.error = False
        except sqlite3.Error:
            self.error = True

    def prune(self, signatures):
        for order_id in list(self.points):
            if self.points[order_id][:2] != signatures.get(order_id):
                self.remove(order_id)
