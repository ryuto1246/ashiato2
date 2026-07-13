import tkinter as tk
import math

from geometry import point_in_polygon

PROJ_COLORS = ['#44cc44', '#44bbcc', '#cc44cc', '#cccc44']
ALIGN_COLOR = '#ffff00'


class EditorCanvas(tk.Canvas):
    NODE_R = 6
    COLORS = {
        'room': '#4488ff', 'obstacle': '#ff5555',
        'grid': '#303030', 'grid_major': '#444444',
        'tile': '#3d3520',
    }

    def __init__(self, parent, app, **kwargs):
        kwargs.setdefault('bg', '#1a1a1a')
        kwargs.setdefault('highlightthickness', 0)
        super().__init__(parent, **kwargs)
        self.app = app
        self.vx, self.vy = 0.0, 0.0
        self.vs = 1.0
        self.mode = 'room'
        self.selected_node = None
        self._dragging = False
        self._pan = None
        self._drag_align_idx = None
        self._drag_poly_start = None
        self._drag_poly_key = None
        self._drag_poly_orig = None

        self.bind('<Button-1>', self._press)
        self.bind('<B1-Motion>', self._drag)
        self.bind('<ButtonRelease-1>', self._release)
        self.bind('<Button-3>', self._right_click)
        self.bind('<Double-Button-1>', self._dbl_click)
        self.bind('<MouseWheel>', self._scroll)
        self.bind('<Configure>', lambda e: self.after_idle(self.redraw))
        self.bind('<Shift-Button-1>', self._pan_start)
        self.bind('<Shift-B1-Motion>', self._pan_move)

    def r2s(self, rx, ry):
        return rx * self.vs + self.vx, ry * self.vs + self.vy

    def s2r(self, sx, sy):
        return (sx - self.vx) / self.vs, (sy - self.vy) / self.vs

    def fit_view(self):
        b = self.app.room_data['boundary']
        if not b:
            return
        w = self.winfo_width() or 800
        h = self.winfo_height() or 600
        xs = [p[0] for p in b]
        ys = [p[1] for p in b]
        # プロジェクタ quad も含めてフィット
        for proj in self.app.room_data.get('projectors', []):
            for p in proj.get('quad', []):
                xs.append(p[0])
                ys.append(p[1])
        # マーカー位置も含めてフィット
        for m in self.app.room_data.get('floor_markers', []):
            pos = m.get('pos')
            if pos:
                xs.append(pos[0])
                ys.append(pos[1])
        rw, rh = max(xs) - min(xs), max(ys) - min(ys)
        if rw > 0 and rh > 0:
            margin = 60
            self.vs = min((w - 2 * margin) / rw, (h - 2 * margin) / rh)
            cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
            self.vx = w / 2 - cx * self.vs
            self.vy = h / 2 - cy * self.vs
        self.redraw()

    def _polys(self):
        d = self.app.room_data
        if self.mode == 'room':
            yield 'room', d['boundary']
        elif self.mode == 'obstacle':
            for i, o in enumerate(d['obstacles']):
                yield f'obs_{i}', o['polygon']
        elif self.mode == 'projection':
            idx = self.app.current_proj_idx
            projectors = d.get('projectors', [])
            if idx < len(projectors):
                yield f'proj_{idx}', projectors[idx]['quad']

    def _find_node(self, sx, sy, r=14):
        best, bd = None, r
        for key, poly in self._polys():
            for i, pt in enumerate(poly):
                px, py = self.r2s(pt[0], pt[1])
                d = math.hypot(px - sx, py - sy)
                if d < bd:
                    best, bd = (key, i), d
        return best

    def _find_align_point(self, sx, sy, r=16):
        for i, pt in enumerate(self.app.room_data.get('alignment_points', [])):
            px, py = self.r2s(pt[0], pt[1])
            if math.hypot(px - sx, py - sy) < r:
                return i
        return None

    def _find_containing_poly(self, sx, sy):
        rx, ry = self.s2r(sx, sy)
        for key, poly in self._polys():
            if point_in_polygon((rx, ry), poly):
                return key, poly
        return None

    def _get_poly_ref(self, key):
        d = self.app.room_data
        if key == 'room':
            return d['boundary']
        elif key.startswith('proj_'):
            pi = int(key.split('_')[1])
            return d['projectors'][pi]['quad']
        elif key.startswith('obs_'):
            oi = int(key.split('_')[1])
            return d['obstacles'][oi]['polygon']
        return None

    def _find_edge(self, sx, sy, r=14):
        best, bd, bi = None, r, None
        for key, poly in self._polys():
            n = len(poly)
            for i in range(n):
                j = (i + 1) % n
                ax, ay = self.r2s(poly[i][0], poly[i][1])
                bx, by = self.r2s(poly[j][0], poly[j][1])
                d = _seg_dist(sx, sy, ax, ay, bx, by)
                if d < bd:
                    best, bd, bi = key, d, i
        return (best, bi) if best else None

    # --- イベント ---
    def _press(self, event):
        if event.state & 0x1:
            return
        if self.app.calibrating or self.app.marker_calibrating:
            return  # キャリブレーション中はプロジェクタウィンドウで操作

        ai = self._find_align_point(event.x, event.y)
        if ai is not None:
            self._drag_align_idx = ai
            self._dragging = True
            self.selected_node = None
            self.redraw()
            return
        self._drag_align_idx = None

        node = self._find_node(event.x, event.y)
        if node:
            self.selected_node = node
            self._dragging = True
            self.redraw()
            return

        poly_hit = self._find_containing_poly(event.x, event.y)
        if poly_hit:
            key, poly = poly_hit
            rx, ry = self.s2r(event.x, event.y)
            self._drag_poly_start = (rx, ry)
            self._drag_poly_key = key
            self._drag_poly_orig = [pt[:] for pt in poly]
            self._dragging = True
            self.selected_node = None
            self.redraw()
            return

        self.selected_node = None
        self.redraw()

    def _drag(self, event):
        if not self._dragging:
            return
        if self._drag_align_idx is not None:
            rx, ry = self.s2r(event.x, event.y)
            pts = self.app.room_data.get('alignment_points', [])
            if self._drag_align_idx < len(pts):
                pts[self._drag_align_idx] = [rx, ry]
            self.redraw()
            return
        if self._drag_poly_start is not None:
            rx, ry = self.s2r(event.x, event.y)
            dx = rx - self._drag_poly_start[0]
            dy = ry - self._drag_poly_start[1]
            key = self._drag_poly_key
            poly = self._get_poly_ref(key)
            if poly is not None:
                for i, orig in enumerate(self._drag_poly_orig):
                    poly[i] = [orig[0] + dx, orig[1] + dy]
                self.app.on_data_changed()
                self.redraw()
            return
        if not self.selected_node:
            return
        key, idx = self.selected_node
        rx, ry = self.s2r(event.x, event.y)
        d = self.app.room_data
        if key == 'room':
            d['boundary'][idx] = [rx, ry]
        elif key.startswith('proj_'):
            pi = int(key.split('_')[1])
            d['projectors'][pi]['quad'][idx] = [rx, ry]
        elif key.startswith('obs_'):
            oi = int(key.split('_')[1])
            d['obstacles'][oi]['polygon'][idx] = [rx, ry]
        self.app.on_data_changed()
        self.redraw()

    def _release(self, event):
        self._dragging = False
        self._drag_align_idx = None
        self._drag_poly_start = None
        self._drag_poly_key = None
        self._drag_poly_orig = None

    def _pan_start(self, event):
        self._pan = (event.x, event.y, self.vx, self.vy)

    def _pan_move(self, event):
        if self._pan:
            self.vx = self._pan[2] + event.x - self._pan[0]
            self.vy = self._pan[3] + event.y - self._pan[1]
            self.redraw()

    def _right_click(self, event):
        ai = self._find_align_point(event.x, event.y)
        if ai is not None:
            pts = self.app.room_data.get('alignment_points', [])
            if ai < len(pts):
                pts.pop(ai)
            self.redraw()
            return
        node = self._find_node(event.x, event.y)
        if not node:
            return
        key, idx = node
        d = self.app.room_data
        if key == 'room' and len(d['boundary']) > 3:
            d['boundary'].pop(idx)
        elif key.startswith('obs_'):
            oi = int(key.split('_')[1])
            if len(d['obstacles'][oi]['polygon']) > 3:
                d['obstacles'][oi]['polygon'].pop(idx)
        self.selected_node = None
        self.app.on_data_changed()
        self.redraw()

    def _dbl_click(self, event):
        if self.mode == 'projection' or self.app.calibrating:
            return
        edge = self._find_edge(event.x, event.y)
        if not edge:
            return
        key, idx = edge
        rx, ry = self.s2r(event.x, event.y)
        d = self.app.room_data
        if key == 'room':
            d['boundary'].insert(idx + 1, [rx, ry])
            self.selected_node = ('room', idx + 1)
        elif key.startswith('obs_'):
            oi = int(key.split('_')[1])
            d['obstacles'][oi]['polygon'].insert(idx + 1, [rx, ry])
            self.selected_node = (key, idx + 1)
        self._dragging = True
        self.app.on_data_changed()
        self.redraw()

    def _scroll(self, event):
        d = event.delta
        if abs(d) > 10:  # Windows style (delta ≈ ±120)
            d = 1 if d > 0 else -1
        f = 1.08 ** d
        f = max(0.5, min(2.0, f))
        self.vx = event.x - (event.x - self.vx) * f
        self.vy = event.y - (event.y - self.vy) * f
        self.vs *= f
        self.redraw()

    # --- 描画 ---
    def redraw(self):
        self.delete('all')
        d = self.app.room_data
        w, h = self.winfo_width(), self.winfo_height()

        self._draw_grid(w, h)
        self._draw_tile_grid(w, h)
        self._fill_poly(d['boundary'], '#182838')

        for obs in d['obstacles']:
            self._fill_poly(obs['polygon'], '#381818')
            self._outline_poly(obs['polygon'], self.COLORS['obstacle'], 2)
        self._outline_poly(d['boundary'], self.COLORS['room'], 2)

        active_idx = self.app.current_proj_idx
        for i, proj in enumerate(d.get('projectors', [])):
            color = PROJ_COLORS[i % len(PROJ_COLORS)]
            is_active = (self.mode == 'projection' and i == active_idx)
            lw = 2 if is_active else 1
            dash = None if is_active else (4, 4)
            self._outline_poly(proj['quad'], color, lw, dash=dash)
            labels = ['TL', 'TR', 'BR', 'BL']
            for j, pt in enumerate(proj['quad']):
                sx, sy = self.r2s(pt[0], pt[1])
                self.create_text(sx, sy - 14, text=f"P{i+1}-{labels[j]}",
                                 fill=color, font=('Helvetica', 8))

        for i, fm in enumerate(d.get('floor_markers', [])):
            self._draw_floor_marker(fm, i)

        for i, pt in enumerate(d.get('alignment_points', [])):
            self._draw_align_point(pt, i)

        # キャリブレーション中: ターゲット矩形を表示
        if self.app.calibrating:
            self._draw_calib_rect()

        if not self.app.calibrating:
            for key, poly in self._polys():
                if key.startswith('proj_'):
                    pi = int(key.split('_')[1])
                    color = PROJ_COLORS[pi % len(PROJ_COLORS)]
                elif key == 'room':
                    color = self.COLORS['room']
                else:
                    color = self.COLORS['obstacle']
                for i, pt in enumerate(poly):
                    sx, sy = self.r2s(pt[0], pt[1])
                    r = self.NODE_R
                    sel = self.selected_node == (key, i)
                    fc = '#ffffff' if sel else color
                    self.create_oval(sx - r, sy - r, sx + r, sy + r,
                                     fill=fc, outline='#ffffff', width=2)

        self._draw_status(w, h)

    def _draw_tile_grid(self, w, h):
        ts = self.app.tile_size
        if ts <= 0:
            return
        rx0, ry0 = self.s2r(0, 0)
        rx1, ry1 = self.s2r(w, h)
        color = self.COLORS['tile']

        import math
        x = math.floor(rx0 / ts) * ts
        while x <= rx1:
            sx, _ = self.r2s(x, 0)
            self.create_line(sx, 0, sx, h, fill=color, width=1)
            x += ts
        y = math.floor(ry0 / ts) * ts
        while y <= ry1:
            _, sy = self.r2s(0, y)
            self.create_line(0, sy, w, sy, fill=color, width=1)
            y += ts

        if ts * self.vs >= 20:
            x = math.floor(rx0 / ts) * ts
            while x <= rx1:
                y = math.floor(ry0 / ts) * ts
                while y <= ry1:
                    sx, sy = self.r2s(x, y)
                    self.create_oval(sx - 2, sy - 2, sx + 2, sy + 2,
                                     fill='#554830', outline='')
                    y += ts
                x += ts

    def _draw_calib_rect(self):
        """キャリブレーション中にターゲット矩形をエディタに表示"""
        room_pts = self.app.get_calib_room_points()
        if len(room_pts) < 4:
            return
        # 矩形を描画
        pts = []
        for p in room_pts:
            sx, sy = self.r2s(p[0], p[1])
            pts.extend([sx, sy])
        self.create_polygon(pts, outline='#00cccc', fill='', width=2, dash=(8, 4))
        # 各角にラベル
        labels = ['1:TL', '2:TR', '3:BR', '4:BL']
        for i, p in enumerate(room_pts):
            sx, sy = self.r2s(p[0], p[1])
            self.create_oval(sx - 5, sy - 5, sx + 5, sy + 5,
                             fill='#00cccc', outline='#ffffff', width=1)
            self.create_text(sx, sy - 12, text=labels[i],
                             fill='#00cccc', font=('Helvetica', 10, 'bold'))

    def _draw_floor_marker(self, marker, idx):
        pos = marker.get('pos')
        if pos is None:
            return
        sx, sy = self.r2s(pos[0], pos[1])
        r = 12
        self.create_oval(sx - r, sy - r, sx + r, sy + r,
                         fill='#ff6600', outline='white', width=2)
        self.create_text(sx, sy, text=marker['name'],
                         fill='white', font=('Helvetica', 9, 'bold'))

    def _draw_align_point(self, pt, idx):
        sx, sy = self.r2s(pt[0], pt[1])
        s = 12
        self.create_line(sx - s, sy, sx + s, sy, fill=ALIGN_COLOR, width=2)
        self.create_line(sx, sy - s, sx, sy + s, fill=ALIGN_COLOR, width=2)
        self.create_oval(sx - 5, sy - 5, sx + 5, sy + 5, outline=ALIGN_COLOR, width=2)
        self.create_text(sx + s + 4, sy - s, text=f"A{idx+1}",
                         fill=ALIGN_COLOR, font=('Helvetica', 9, 'bold'), anchor='w')

    def _draw_status(self, w, h):
        if self.app.calibrating:
            pi = self.app.calib_proj_idx + 1
            self.create_text(w // 2, 20,
                             text=f"CALIBRATING P{pi}: Drag markers in projector window | Enter: Apply | Esc: Cancel",
                             fill='#00cccc', font=('Helvetica', 12, 'bold'))
        elif self.app.marker_calibrating:
            pi = self.app.marker_calib_proj_idx + 1
            n = len(self.app.marker_calib_active)
            self.create_text(w // 2, 20,
                             text=f"MARKER CALIBRATION P{pi}: Drag markers in projector window ({n} observed)",
                             fill='#ff6600', font=('Helvetica', 12, 'bold'))
        else:
            mode_jp = {'room': 'Room', 'obstacle': 'Obstacle', 'projection': 'Projection'}
            extra = ''
            if self.mode == 'projection':
                extra = f' [P{self.app.current_proj_idx + 1}]'
            self.create_text(10, h - 10, anchor='sw',
                             text=f"[{mode_jp.get(self.mode, self.mode)}{extra}] "
                                  f"Scroll:Zoom  Shift+Drag:Pan  DblClick:AddNode  RightClick:DelNode  DragInside:Move",
                             fill='#666', font=('Helvetica', 10))

    def _draw_grid(self, w, h):
        rx0, ry0 = self.s2r(0, 0)
        rx1, ry1 = self.s2r(w, h)
        # 画面上のピクセル間隔が 25-200px の範囲に収まるよう sp を調整
        # sp は 10, 20, 50, 100, 200, 500, ... の系列を使う
        steps = [10, 20, 50, 100, 200, 500, 1000, 2000, 5000, 10000]
        sp = steps[0]
        for s in steps:
            if s * self.vs >= 25:
                sp = s
                break
        else:
            sp = steps[-1]
        major = sp * 5
        x = int(rx0 // sp) * sp
        count = 0
        while x <= rx1 and count < 500:
            sx, _ = self.r2s(x, 0)
            xi = int(round(x))
            c = self.COLORS['grid_major'] if xi % major == 0 else self.COLORS['grid']
            self.create_line(sx, 0, sx, h, fill=c, dash=(1, 3))
            x += sp
            count += 1
        y = int(ry0 // sp) * sp
        count = 0
        while y <= ry1 and count < 500:
            _, sy = self.r2s(0, y)
            yi = int(round(y))
            c = self.COLORS['grid_major'] if yi % major == 0 else self.COLORS['grid']
            self.create_line(0, sy, w, sy, fill=c, dash=(1, 3))
            y += sp
            count += 1

    def _fill_poly(self, poly, color):
        if len(poly) < 3:
            return
        pts = []
        for p in poly:
            sx, sy = self.r2s(p[0], p[1])
            pts.extend([sx, sy])
        self.create_polygon(pts, fill=color, outline='')

    def _outline_poly(self, poly, color, width, dash=None):
        if len(poly) < 2:
            return
        pts = []
        for p in poly:
            sx, sy = self.r2s(p[0], p[1])
            pts.extend([sx, sy])
        kw = {'outline': color, 'fill': '', 'width': width}
        if dash:
            kw['dash'] = dash
        self.create_polygon(pts, **kw)



def _seg_dist(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    l2 = dx * dx + dy * dy
    if l2 == 0:
        return math.hypot(px - ax, py - ay)
    t = max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / l2))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))
