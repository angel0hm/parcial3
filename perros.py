import json
import os
import math
import time
from datetime import datetime

from kivy.app import App
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.screenmanager import ScreenManager, Screen, SlideTransition
from kivy.uix.widget import Widget
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.textinput import TextInput
from kivy.uix.scrollview import ScrollView
from kivy.uix.popup import Popup
from kivy.graphics import Color, Ellipse, Line, Rectangle
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.event import EventDispatcher
from kivy.properties import StringProperty, ListProperty, ObjectProperty, NumericProperty, BooleanProperty

# --- CONFIGURACIÓN ---
DATA_FILE = "walkme_history.json"
MAP_IMAGE = "map_bg.png"
GUINDA = (0.5, 0, 0.13, 1)
TEXT_COLOR = (0.2, 0.2, 0.2, 1)

# ==========================================
# 1. MODEL (Datos puros)
# ==========================================
class WalkerModel:
    def __init__(self, id, name, rating, pos, rate, color):
        self.id = id
        self.name = name
        self.rating = rating
        self.pos = pos
        self.rate_per_min = rate
        self.color = color
        self.available = True

class WalkSessionModel:
    def __init__(self, owner, walker, origin, dest, minutes, cost):
        self.id = int(time.time())
        self.owner = owner
        self.walker = walker # WalkerModel
        self.origin = origin
        self.destination = dest
        self.minutes = minutes
        self.cost = cost
        self.status = "active"
        self.date = datetime.now().isoformat()

# ==========================================
# 2. VIEWMODEL (Lógica y Estado)
# ==========================================
class WalkMeViewModel(EventDispatcher):
    # Propiedades Observables (La Vista reacciona a esto)
    user_name = StringProperty("")
    walkers = ListProperty([]) # Lista de WalkerModel
    history = ListProperty([]) # Lista de dicts
    
    # Estado del paseo actual
    current_walk = ObjectProperty(None, allownone=True)
    tracking_walker_pos = ListProperty([0, 0])
    tracking_path = ListProperty([])
    tracking_status = StringProperty("")
    
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._load_history()
        self._init_walkers()

    def _init_walkers(self):
        # Simulamos cargar datos del backend
        self.walkers = [
            WalkerModel(1, "Carlos", 4.8, [100, 300], 2.5, (1, 0, 0)),
            WalkerModel(2, "Ana", 4.6, [300, 500], 2.0, (0, 1, 0)),
            WalkerModel(3, "Luis", 4.9, [200, 800], 3.0, (0, 0, 1)),
        ]

    def login(self, name):
        self.user_name = name
        # Aquí podrías guardar en JSON user data si quisieras

    def calculate_cost(self, walker, minutes):
        return walker.rate_per_min * minutes

    def request_walk(self, origin, dest, minutes):
        # Lógica de negocio: Buscar más cercano
        nearest = min(
            [w for w in self.walkers if w.available],
            key=lambda w: math.hypot(w.pos[0]-origin[0], w.pos[1]-origin[1]),
            default=None
        )
        
        if not nearest:
            return False, "No hay paseadores disponibles"

        cost = self.calculate_cost(nearest, minutes)
        
        # Crear sesión
        new_walk = WalkSessionModel(self.user_name, nearest, origin, dest, minutes, cost)
        self.current_walk = new_walk
        
        # Marcar paseador ocupado
        nearest.available = False
        self.walkers = self.walkers[:] # Forzar refresco de lista
        
        # Guardar en historial
        self._add_to_history(new_walk)
        
        # Iniciar simulación
        self._start_simulation(new_walk)
        return True, nearest

    def _start_simulation(self, walk):
        self.tracking_path = []
        self.path_points_calc = self._calculate_route(walk.walker.pos, walk.origin, walk.destination)
        self.sim_index = 0
        self.tracking_status = "El paseador va hacia ti..."
        # Iniciar Clock
        Clock.schedule_interval(self._update_sim_step, 0.05)

    def _calculate_route(self, p1, p2, p3):
        points = []
        # Tramo 1: Walker -> Origen
        for i in range(50):
            t = i/50
            x = p1[0] + (p2[0] - p1[0]) * t
            y = p1[1] + (p2[1] - p1[1]) * t
            points.append([x,y])
        # Tramo 2: Origen -> Destino
        for i in range(150):
            t = i/150
            x = p2[0] + (p3[0] - p2[0]) * t
            y = p2[1] + (p3[1] - p2[1]) * t
            points.append([x,y])
        return points

    def _update_sim_step(self, dt):
        if not self.current_walk: return False

        if self.sim_index < len(self.path_points_calc):
            pos = self.path_points_calc[self.sim_index]
            
            # ACTUALIZAR ESTADO (La Vista observará esto)
            self.tracking_walker_pos = pos
            self.tracking_path = self.tracking_path + [pos] # Forzar evento de cambio
            
            # Actualizar posición real del walker en la lista
            self.current_walk.walker.pos = pos
            
            if self.sim_index == 50:
                self.tracking_status = "¡Recogió a tu mascota!"
            
            self.sim_index += 1
            return True
        else:
            self.finish_walk()
            return False

    def finish_walk(self):
        if self.current_walk:
            self.tracking_status = "Paseo finalizado."
            self.current_walk.walker.available = True
            self.current_walk.status = "completed"
            self._update_history_status(self.current_walk)
            self.current_walk = None
            self.walkers = self.walkers[:] # Refrescar mapa

    # --- Persistencia ---
    def _load_history(self):
        if os.path.exists(DATA_FILE):
            try:
                with open(DATA_FILE, "r", encoding="utf-8") as f:
                    self.history = json.load(f)
            except: self.history = []

    def _add_to_history(self, walk):
        record = {
            "id": walk.id,
            "date": walk.date,
            "walker_name": walk.walker.name,
            "cost": walk.cost,
            "status": walk.status
        }
        self.history.append(record)
        self._save_file()

    def _update_history_status(self, walk):
        # Buscar y actualizar en la lista de dicts
        for h in self.history:
            if h["id"] == walk.id:
                h["status"] = "completed"
        self._save_file()

    def _save_file(self):
        try:
            with open(DATA_FILE, "w", encoding="utf-8") as f:
                json.dump(self.history, f, indent=2)
        except Exception as e: print(e)


# ==========================================
# 3. VIEWS (UI)
# ==========================================

# Widget reutilizable para el mapa
class MapView(Widget):
    def __init__(self, viewmodel, mode="view", **kwargs):
        super().__init__(**kwargs)
        self.vm = viewmodel
        self.mode = mode
        self.origin = None
        self.destination = None
        
        # BINDING: Cuando cambie la lista de walkers o la posición de tracking, redibujar
        self.vm.bind(walkers=self.draw_map)
        self.vm.bind(tracking_walker_pos=self.draw_map)
        self.bind(pos=self.draw_map, size=self.draw_map)

    def on_touch_down(self, touch):
        if not self.collide_point(*touch.pos): return False
        if self.mode == "select":
            if not self.origin:
                self.origin = (touch.x, touch.y)
            else:
                self.destination = (touch.x, touch.y)
            self.draw_map()
            
            # Notificar al padre (Screen) para que actualice textos
            if hasattr(self.parent.parent, 'update_labels'):
                self.parent.parent.update_labels()
            return True
        return super().on_touch_down(touch)

    def draw_map(self, *args):
        self.canvas.clear()
        with self.canvas:
            Color(1,1,1,1)
            try: Rectangle(pos=self.pos, size=self.size, source=MAP_IMAGE)
            except: 
                Color(0.9,0.9,0.9,1)
                Rectangle(pos=self.pos, size=self.size)

            # Dibujar Walkers desde el ViewModel
            for w in self.vm.walkers:
                if w.available or (self.mode == 'track' and w == self.vm.current_walk.walker):
                    Color(*w.color + (1,))
                    Ellipse(pos=(w.pos[0]-15, w.pos[1]-15), size=(30, 30))

            if self.origin:
                Color(0, 0.6, 0, 1)
                Ellipse(pos=(self.origin[0]-10, self.origin[1]-10), size=(20, 20))

            if self.destination:
                Color(0.9, 0, 0, 1)
                Ellipse(pos=(self.destination[0]-10, self.destination[1]-10), size=(20, 20))

            # Dibujar ruta de tracking desde el ViewModel
            if self.mode == 'track' and self.vm.tracking_path:
                Color(0, 0, 1, 1)
                pts = []
                for p in self.vm.tracking_path: pts.extend(p)
                if len(pts) > 4: Line(points=pts, width=2)


class HomeScreen(Screen):
    def __init__(self, vm, **kwargs):
        super().__init__(**kwargs)
        self.vm = vm
        self.layout = BoxLayout(orientation='vertical', padding=15, spacing=10)
        self.add_widget(self.layout)

    def on_enter(self):
        self.layout.clear_widgets()
        # Header con Binding manual
        self.layout.add_widget(Label(text="WalkMe MVVM", font_size='32sp', color=GUINDA, size_hint=(1, 0.15), bold=True))
        
        lbl_user = Label(text=f"Usuario: {self.vm.user_name or 'Invitado'}", color=TEXT_COLOR, size_hint=(1, 0.05))
        self.layout.add_widget(lbl_user)
        
        # Mapa
        map_box = FloatLayout(size_hint=(1, 0.5))
        self.map_view = MapView(self.vm, mode="view")
        map_box.add_widget(self.map_view)
        self.layout.add_widget(map_box)

        # Botones
        btns = BoxLayout(orientation='vertical', spacing=10, size_hint=(1, 0.3))
        btns.add_widget(Button(text="Login", background_color=GUINDA, on_press=self._login_popup))
        btns.add_widget(Button(text="Solicitar Paseo", background_color=GUINDA, on_press=lambda x: self._nav('request')))
        btns.add_widget(Button(text="Historial", background_color=(0.3,0.3,0.3,1), on_press=lambda x: self._nav('history')))
        self.layout.add_widget(btns)
    
    def _nav(self, name):
        self.manager.current = name

    def _login_popup(self, instance):
        def on_confirm(text):
            self.vm.login(text)
            self.on_enter() # Refrescar
        
        content = BoxLayout(orientation='vertical')
        inp = TextInput(hint_text="Nombre")
        content.add_widget(inp)
        btn = Button(text="Guardar", background_color=GUINDA)
        popup = Popup(title="Login", content=content, size_hint=(0.8, 0.4))
        btn.bind(on_press=lambda x: [on_confirm(inp.text), popup.dismiss()])
        content.add_widget(btn)
        popup.open()

class RequestScreen(Screen):
    def __init__(self, vm, **kwargs):
        super().__init__(**kwargs)
        self.vm = vm

    def on_enter(self):
        self.clear_widgets()
        layout = BoxLayout(orientation='vertical', padding=10, spacing=5)
        
        # Header
        top = BoxLayout(size_hint=(1, 0.1))
        btn_back = Button(text="<", size_hint=(0.2,1), on_press=lambda x: setattr(self.manager, 'current', 'home'))
        top.add_widget(btn_back)
        top.add_widget(Label(text="Solicitar", color=TEXT_COLOR, font_size='20sp'))
        layout.add_widget(top)

        # Mapa
        self.map_view = MapView(self.vm, mode="select", size_hint=(1, 0.5))
        layout.add_widget(self.map_view)

        # Form
        self.lbl_info = Label(text="Origen: ... Destino: ...", color=TEXT_COLOR, size_hint=(1, 0.1))
        layout.add_widget(self.lbl_info)
        
        self.txt_min = TextInput(text="30", multiline=False, size_hint=(1, 0.1))
        layout.add_widget(self.txt_min)

        btn = Button(text="Confirmar", background_color=GUINDA, size_hint=(1, 0.15))
        btn.bind(on_press=self._confirm)
        layout.add_widget(btn)
        
        self.add_widget(layout)

    def update_labels(self):
        o = self.map_view.origin
        d = self.map_view.destination
        self.lbl_info.text = f"Org: {int(o[0])},{int(o[1])} Dest: {int(d[0] if d else 0)},{int(d[1] if d else 0)}"

    def _confirm(self, instance):
        if not self.map_view.origin: return
        dest = self.map_view.destination or (self.map_view.origin[0]+50, self.map_view.origin[1]+50)
        mins = int(self.txt_min.text) if self.txt_min.text.isdigit() else 30
        
        success, result = self.vm.request_walk(self.map_view.origin, dest, mins)
        
        if success:
            self.manager.current = 'tracking'
        else:
            popup = Popup(title="Error", content=Label(text=result), size_hint=(0.6, 0.3))
            popup.open()

class TrackingScreen(Screen):
    def __init__(self, vm, **kwargs):
        super().__init__(**kwargs)
        self.vm = vm
        # Bindeamos cambios de estado del VM para actualizar UI automáticamente
        self.vm.bind(tracking_status=self._update_status_label)
        self.vm.bind(current_walk=self._check_finished)

    def on_enter(self):
        self.clear_widgets()
        layout = BoxLayout(orientation='vertical')
        
        layout.add_widget(Label(text="En curso...", color=GUINDA, font_size='24sp', size_hint=(1,0.1)))
        
        self.lbl_status = Label(text=self.vm.tracking_status, color=TEXT_COLOR, size_hint=(1,0.1))
        layout.add_widget(self.lbl_status)
        
        self.map_view = MapView(self.vm, mode="track")
        layout.add_widget(self.map_view)
        
        self.add_widget(layout)

    def _update_status_label(self, instance, value):
        if hasattr(self, 'lbl_status'):
            self.lbl_status.text = value

    def _check_finished(self, instance, value):
        # Si current_walk pasa a None mientras estamos aquí, volvemos a home
        if value is None and self.manager.current == 'tracking':
            Clock.schedule_once(lambda dt: setattr(self.manager, 'current', 'home'), 1)

class HistoryScreen(Screen):
    def __init__(self, vm, **kwargs):
        super().__init__(**kwargs)
        self.vm = vm

    def on_enter(self):
        self.clear_widgets()
        layout = BoxLayout(orientation='vertical')
        # Header
        top = BoxLayout(size_hint=(1, 0.1))
        top.add_widget(Button(text="<", size_hint=(0.2,1), on_press=lambda x: setattr(self.manager, 'current', 'home')))
        top.add_widget(Label(text="Historial", color=TEXT_COLOR))
        layout.add_widget(top)
        
        scroll = ScrollView()
        list_box = BoxLayout(orientation='vertical', size_hint_y=None, spacing=5, padding=10)
        list_box.bind(minimum_height=list_box.setter('height'))
        
        for h in reversed(self.vm.history):
            txt = f"{h.get('date', '')[:16]} | {h.get('walker_name')} | ${h.get('cost',0):.2f}"
            lbl = Label(text=txt, color=TEXT_COLOR, size_hint_y=None, height=60)
            with lbl.canvas.before:
                Color(0.9,0.9,0.9,1); Rectangle(pos=lbl.pos, size=lbl.size)
            list_box.add_widget(lbl)
            
        scroll.add_widget(list_box)
        layout.add_widget(scroll)
        self.add_widget(layout)

class WalkMeApp(App):
    def build(self):
        Window.clearcolor = (1, 1, 1, 1)
        # INYECCIÓN DE DEPENDENCIAS (Creamos el VM y lo pasamos)
        vm = WalkMeViewModel()
        
        sm = ScreenManager()
        sm.add_widget(HomeScreen(vm, name='home'))
        sm.add_widget(RequestScreen(vm, name='request'))
        sm.add_widget(TrackingScreen(vm, name='tracking'))
        sm.add_widget(HistoryScreen(vm, name='history'))
        return sm

if __name__ == "__main__":
    WalkMeApp().run()