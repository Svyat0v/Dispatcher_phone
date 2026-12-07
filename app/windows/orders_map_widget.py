"""Офлайн-карта Твери и Калининского округа, отдельная от рабочей БД."""
import json
import sqlite3
from PySide6.QtCore import Qt, QObject, QTimer, QUrl, Slot, Signal, QRunnable, QThreadPool
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QApplication, QLabel, QVBoxLayout, QWidget
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineCore import (QWebEnginePage, QWebEngineProfile, QWebEngineSettings, QWebEngineUrlRequestInterceptor)
from PySide6.QtWebEngineWidgets import QWebEngineView
from app.windows.offline_geocoder import OfflineData, data_dir
from app.windows.manual_map_points import ManualPoints, valid_point


class OfflineOnly(QWebEngineUrlRequestInterceptor):
    def interceptRequest(self, info):
        if info.requestUrl().scheme() not in ('file','qrc','data','about'):
            info.block(True)


class MapPage(QWebEnginePage):
    def __init__(self,profile,url,parent):
        super().__init__(profile,parent);self.local_url=url
    def acceptNavigationRequest(self,url,navigation_type,is_main_frame):
        if url==self.local_url or url==QUrl('about:blank'):
            return super().acceptNavigationRequest(url,navigation_type,is_main_frame)
        if navigation_type==QWebEnginePage.NavigationType.NavigationTypeLinkClicked and url==QUrl('https://www.openstreetmap.org/copyright'):
            QDesktopServices.openUrl(url)
        return False


def map_profile():
    app=QApplication.instance();profile=getattr(app,'_dispatcher_offline_profile',None)
    if profile is None:
        profile=QWebEngineProfile(app)
        interceptor=OfflineOnly(profile);profile.setUrlRequestInterceptor(interceptor)
        profile._offline_interceptor=interceptor;app._dispatcher_offline_profile=profile
    return profile


class FeatureSignals(QObject):
    finished = Signal(int, str)


class FeatureTask(QRunnable):
    def __init__(self, path, request):
        super().__init__()
        self.path = path
        self.request = request
        self.signals = FeatureSignals()

    def run(self):
        request_id, *bounds = self.request
        data = None
        try:
            # SQLite connections belong to their own thread.
            data = OfflineData(self.path)
            result = data.features(*bounds)
        except Exception:
            result = {'features': [], 'error': 'Не удалось прочитать локальную карту'}
        finally:
            if data is not None:
                data.db.close()
        self.signals.finished.emit(request_id, json.dumps(result, ensure_ascii=False, separators=(',', ':')))


class Bridge(QObject):
    featuresReady = Signal(int, str)

    def __init__(self, widget):
        super().__init__(widget)
        self.widget = widget
        self.active = None
        self.pending = None

    @Slot(int, float, float, float, float, int)
    def requestFeatures(self, request_id, west, south, east, north, zoom):
        # Only one active query and the latest pending viewport.
        self.pending = (request_id, west, south, east, north, zoom)
        if self.active is None:
            self._start_next()

    def _start_next(self):
        if self.pending is None:
            return
        self.active = FeatureTask(self.widget._data_path, self.pending)
        self.pending = None
        self.active.signals.finished.connect(self._finished, Qt.ConnectionType.QueuedConnection)
        QThreadPool.globalInstance().start(self.active)

    @Slot(int, str)
    def _finished(self, request_id, result):
        self.active = None
        # The JS also discards out-of-date responses.
        if self.pending is None:
            self.featuresReady.emit(request_id, result)
        self._start_next()

    @Slot(str)
    def markerClicked(self, order_id):
        if order_id in {row['id'] for row in self.widget._visible}:
            self.widget.marker_clicked.emit(order_id)

    @Slot(str, float, float)
    def savePoint(self, order_id, lat, lon):
        self.widget.save_manual_point(order_id, lat, lon)

    @Slot(str)
    def removePoint(self, order_id):
        self.widget.remove_manual_point(order_id)

    @Slot()
    def ready(self):
        QTimer.singleShot(0, self.widget._map_initialized)


class OrdersMapWidget(QWidget):
    marker_clicked = Signal(str)
    def __init__(self,parent=None):
        super().__init__(parent)
        folder=data_dir();missing=[n for n in ('index.html','leaflet.js','leaflet.css','offline_map.sqlite') if not (folder/n).is_file()]
        if missing:raise OSError(f'В {folder} нет локальной карты. Выполните python tools/prepare_map.py')
        self._data_path=folder/'offline_map.sqlite'
        self.manual = ManualPoints(folder/'manual_points.sqlite')
        self._signatures = {}
        try:self.data=OfflineData(self._data_path)
        except sqlite3.Error as error:raise OSError('Не удалось открыть локальную базу карты') from error
        self._ready=False;self._addresses={};self._visible=[];self._reset_ids=set();self._selected=None;self._focus_selected=False
        layout=QVBoxLayout(self);layout.setContentsMargins(0,0,0,0);layout.setSpacing(3)
        self.address_label=QLabel('Тверь и Калининский округ — локальная карта');self.address_label.setTextFormat(Qt.TextFormat.PlainText);self.address_label.setWordWrap(True);layout.addWidget(self.address_label)
        self.view=QWebEngineView(self);self.view.setMinimumHeight(140)
        url=QUrl.fromLocalFile(str((folder/'index.html').resolve()));self.view.setPage(MapPage(map_profile(),url,self.view))
        settings=self.view.settings();settings.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls,False);settings.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessFileUrls,True);settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptCanOpenWindows,False)
        self.channel=QWebChannel(self.view.page());self.bridge=Bridge(self);self.channel.registerObject('mapData',self.bridge);self.view.page().setWebChannel(self.channel)
        self.view.loadStarted.connect(self._load_started);self.view.loadFinished.connect(self._loaded);layout.addWidget(self.view,1);self.view.setUrl(url)
    def _load_started(self):self._ready=False
    def _loaded(self,ok):
        if not ok:
            QTimer.singleShot(1500,self._report_load_failure)
    def _report_load_failure(self):
        if not self._ready:
            self.address_label.setText('Не удалось открыть локальную карту. Остальные функции заявок доступны.')
    def _map_initialized(self):
        self._ready=True;self._update_label();self._sync();self.refresh_view()
    def set_orders(self,all_orders,visible_orders):
        addresses={str(o.id):o.address or '' for o in all_orders}
        self._reset_ids.update(key for key,value in self._addresses.items() if key not in addresses or addresses[key]!=value)
        self._addresses=addresses
        self._signatures={str(o.id):(o.address or '', str(o.created_at)) for o in all_orders}
        self.manual.prune(self._signatures)
        self._visible=[]
        for o in visible_orders:
            try:point=self.data.locate(o.address or '')
            except sqlite3.Error:point=None
            key=str(o.id)
            self._visible.append({'id':key,'priority':o.priority or '', 'status':o.status or '', 'point':point, 'manualPoint':self.manual.get(key,self._signatures[key])})
        if self._selected not in {row['id'] for row in self._visible}:
            self._selected=None;self._focus_selected=False
        self._update_label();self._sync()

    def save_manual_point(self, order_id, lat, lon):
        if order_id != self._selected or order_id not in self._signatures or not valid_point(lat,lon):
            return
        if not self.manual.set(order_id,self._signatures[order_id],lat,lon):return
        self._refresh_manual(order_id)

    def remove_manual_point(self, order_id):
        if order_id != self._selected or order_id not in self._signatures:return
        self.manual.remove(order_id)
        self._refresh_manual(order_id)

    def _refresh_manual(self, order_id):
        for row in self._visible:
            if row['id']==order_id:
                row['manualPoint']=self.manual.get(order_id,self._signatures[order_id])
        self._update_label();self._sync()

    def select_order(self,order_id,focus=False):
        next_id=str(order_id) if order_id is not None else None
        if next_id==self._selected and not focus:return
        self._selected=next_id;self._focus_selected=bool(focus);self._update_label()
        if self._ready:self._send_selection()
    def _update_label(self):
        if self._selected in self._addresses:
            row=next((r for r in self._visible if r['id']==self._selected),{})
            status='Ручная метка' if row.get('manualPoint') else ('Адрес найден' if row.get('point') else 'Адрес не найден — укажите точку')
            self.address_label.setText(f'Заявка № {self._selected} — {self._addresses[self._selected]} | {status}')
        else:
            count=sum(row['point'] is not None for row in self._visible)
            manual_count=sum(row['manualPoint'] is not None for row in self._visible)
            self.address_label.setText(f'Тверь и Калининский округ | Автоматически: {count} из {len(self._visible)} | Ручных: {manual_count}. Выберите заявку.')
        if self.manual.error:
            self.address_label.setText(self.address_label.text()+" | Не удалось сохранить ручные метки на диск")
    def _send_selection(self):
        focus=self._focus_selected and self.isVisible();self.view.page().runJavaScript(f'window.dispatchMap.select({json.dumps(self._selected)}, {json.dumps(focus)});');
        if self.isVisible():self._focus_selected=False
    def _sync(self):
        if not self._ready:return
        self.view.page().runJavaScript(f'window.dispatchMap.updateOrders({json.dumps(self._visible)}, {json.dumps(sorted(self._reset_ids))});');self._reset_ids.clear();self._send_selection()
    def refresh_view(self):
        if self._ready:self.view.page().runJavaScript('window.dispatchMap.resize();')
    def showEvent(self,event):
        super().showEvent(event)
        # QWebEngine can finish layout after QWidget.showEvent.
        for delay in (0, 100, 350):
            QTimer.singleShot(delay, self.refresh_view)
