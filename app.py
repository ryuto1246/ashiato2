import tkinter as tk
from tkinter import messagebox, filedialog
import copy
import json
import math
import cv2
import numpy as np
from PIL import Image, ImageTk

from editor_canvas import EditorCanvas, PROJ_COLORS
from preset_manager import PresetManager
from projection_window import ProjectionWindow, PreviewWindow
from sidebar import build_sidebar
from renderer import render_frame, render_calibration_frame, render_capture_frame
from geometry import compute_homography
from app_calibration import CalibrationMixin
from window_capture import capture_window

DEFAULT_ROOM = {
    'boundary': [[50, 50], [750, 50], [750, 550], [50, 550]],
    'obstacles': [
        {'name': 'desk', 'polygon': [[280, 200], [520, 200], [520, 330], [280, 330]]}
    ],
    'projectors': [
        {
            'name': 'Projector 1',
            'quad': [[60, 60], [420, 55], [430, 540], [50, 530]],
            'resolution': [1920, 1080],
        },
        {
            'name': 'Projector 2',
            'quad': [[410, 55], [740, 65], [750, 535], [420, 540]],
            'resolution': [1920, 1080],
        },
    ],
    'alignment_points': [],
    'floor_markers': [],
    'marker_distances': [],
    'edge_blur_enabled': False,
    'edge_blur_size': 30,
    'capture_scale': 1.0,
}


class App(CalibrationMixin):
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("Ashiato - 足跡プロジェクション")
        self.root.geometry("1200x800")
        self.root.configure(bg='#2b2b2b')

        self.room_data = copy.deepcopy(DEFAULT_ROOM)
        self.preset_mgr = PresetManager()
        self.current_proj_idx = 0
        self.proj_windows = {}
        self.preview_windows = {}

        self.tile_size = 30
        self.room_data['tile_size'] = self.tile_size

        # キャリブレーション状態
        self.calibrating = False
        self.calib_proj_idx = 0
        self.calib_marker_positions = {}   # {proj_idx: [[nx, ny], ...]} 0-1正規化
        self.calib_selected_marker = -1

        # ポジショニング状態 (mode: 'move' | 'rotate' | 'scale' | 'global_rotate')
        self.positioning = False
        self.position_mode = 'move'
        self.position_proj_idx = 0
        self.position_quad_backup = None
        self.global_rotate_backup = None  # [[quad], ...] 全プロジェクタのバックアップ

        # マーカーキャリブレーション (per-projector)
        self.marker_calibrating = False
        self.marker_calib_proj_idx = 0
        self.marker_calib_positions = {}  # {marker_idx: [nx, ny]} 0-1正規化
        self.marker_calib_selected = -1
        self.marker_calib_active = set()  # 有効(観測対象)マーカーのインデックス

        # アライメント
        self._align_flip = False  # 0共有マーカー時の2解切り替え

        # キャプチャモード
        self.capture_mode = False
        self.capture_window_info = None

        # デバッグ: プロジェクタウィンドウのキャンバス寸法を表示 (d キーでトグル)
        self._debug_show_canvas_size = True

        self._build_ui()
        self._update()

    # ─── UI構築 ───
    def _build_ui(self):
        paned = tk.PanedWindow(self.root, orient=tk.HORIZONTAL, sashwidth=6,
                               bg='#444444', sashrelief=tk.RAISED)
        paned.pack(fill=tk.BOTH, expand=True)
        self._paned = paned

        sidebar = tk.Frame(paned, bg='#2b2b2b')
        paned.add(sidebar, minsize=200, width=280)

        # スクロール可能サイドバー
        self._sb_canvas = tk.Canvas(sidebar, bg='#2b2b2b', highlightthickness=0)
        sb_scroll = tk.Scrollbar(sidebar, orient=tk.VERTICAL, command=self._sb_canvas.yview)
        self._sb_canvas.configure(yscrollcommand=sb_scroll.set)
        sb_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self._sb_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        inner = tk.Frame(self._sb_canvas, bg='#2b2b2b')
        self._sb_win_id = self._sb_canvas.create_window((0, 0), window=inner, anchor='nw')
        inner.bind('<Configure>', lambda e: self._sb_canvas.configure(
            scrollregion=self._sb_canvas.bbox('all')))
        self._sb_canvas.bind('<Configure>', lambda e: self._sb_canvas.itemconfigure(
            self._sb_win_id, width=e.width))
        def _on_sb_scroll(event):
            self._sb_canvas.yview_scroll(-1 if event.delta > 0 else 1, 'units')
        self._sb_canvas.bind('<MouseWheel>', _on_sb_scroll)
        inner.bind('<MouseWheel>', _on_sb_scroll)
        self._sb_inner = inner
        def _bind_scroll_recursive(widget):
            widget.bind('<MouseWheel>', _on_sb_scroll)
            for child in widget.winfo_children():
                _bind_scroll_recursive(child)
        inner.after(200, lambda: _bind_scroll_recursive(inner))

        build_sidebar(self, inner)

        # Editor
        self.editor = EditorCanvas(paned, self)
        paned.add(self.editor, minsize=400)

        # Shortcuts
        self.root.bind('1', lambda e: self._set_mode('room'))
        self.root.bind('2', lambda e: self._set_mode('obstacle'))
        self.root.bind('3', lambda e: self._set_mode('projection'))
        self.root.bind('f', lambda e: self._fit())
        self.root.bind('p', lambda e: self._open_proj())
        self.root.bind('<Escape>', self._on_escape)

        self._refresh_proj_list()
        self.root.after(100, self._fit)

    # ─── Tile ───
    def _set_tile_size(self):
        try:
            v = float(self._tile_var.get())
            self.tile_size = v if v >= 1.0 else 0.0
        except ValueError:
            self.tile_size = 0.0
        self.room_data['tile_size'] = self.tile_size
        self.editor.redraw()

    # ─── Edge Blur ───
    def _on_edge_blur_toggle(self):
        self.room_data['edge_blur_enabled'] = bool(self._edge_blur_var.get())

    def _set_edge_blur_size(self):
        try:
            v = float(self._edge_blur_size_var.get())
            self.room_data['edge_blur_size'] = max(0.0, v)
        except ValueError:
            pass

    def _set_capture_scale(self):
        try:
            v = float(self._capture_scale_var.get())
            self.room_data['capture_scale'] = max(0.01, v)
        except ValueError:
            pass

    # ─── Mode ───
    def _mode_changed(self):
        self.editor.mode = self._mode_var.get()
        self.editor.selected_node = None
        self.editor.redraw()

    def _set_mode(self, m):
        if self.calibrating:
            return
        self._mode_var.set(m)
        self._mode_changed()

    def _on_escape(self, event=None):
        if self.calibrating:
            self.calibrating = False
            self.editor.redraw()
        elif self.marker_calibrating:
            self._cancel_marker_calibration()
        elif self.positioning:
            self.cancel_positioning()

    # ─── Obstacles ───
    def _add_obstacle(self):
        b = self.room_data['boundary']
        cx = sum(p[0] for p in b) / len(b)
        cy = sum(p[1] for p in b) / len(b)
        s = 50
        self.room_data['obstacles'].append({
            'name': f'obstacle_{len(self.room_data["obstacles"])}',
            'polygon': [[cx - s, cy - s], [cx + s, cy - s], [cx + s, cy + s], [cx - s, cy + s]]
        })
        self._set_mode('obstacle')

    def _rm_obstacle(self):
        if self.room_data['obstacles']:
            self.room_data['obstacles'].pop()
            self.editor.selected_node = None
            self.editor.redraw()

    # ─── Projectors ───
    def _refresh_proj_list(self):
        self._proj_lb.delete(0, tk.END)
        for i, p in enumerate(self.room_data.get('projectors', [])):
            self._proj_lb.insert(tk.END, f"P{i+1}: {p.get('name', f'Projector {i+1}')}")
        if self.current_proj_idx < self._proj_lb.size():
            self._proj_lb.selection_set(self.current_proj_idx)
        self._sync_res_display()

    def _on_proj_select(self, event=None):
        sel = self._proj_lb.curselection()
        if sel:
            self._save_current_res()
            self.current_proj_idx = sel[0]
            self._sync_res_display()
            if self.editor.mode == 'projection':
                self.editor.selected_node = None
                self.editor.redraw()

    def _sync_res_display(self):
        projectors = self.room_data.get('projectors', [])
        if self.current_proj_idx < len(projectors):
            res = projectors[self.current_proj_idx].get('resolution', [1920, 1080])
            self._res_w.set(str(res[0]))
            self._res_h.set(str(res[1]))

    def _save_current_res(self):
        projectors = self.room_data.get('projectors', [])
        if self.current_proj_idx < len(projectors):
            try:
                projectors[self.current_proj_idx]['resolution'] = [
                    int(self._res_w.get()), int(self._res_h.get())
                ]
            except ValueError:
                pass

    def _add_projector(self):
        b = self.room_data['boundary']
        cx = sum(p[0] for p in b) / len(b)
        cy = sum(p[1] for p in b) / len(b)
        xs = [p[0] for p in b]
        ys = [p[1] for p in b]
        hw = (max(xs) - min(xs)) * 0.3
        hh = (max(ys) - min(ys)) * 0.4
        n = len(self.room_data.get('projectors', []))
        self.room_data.setdefault('projectors', []).append({
            'name': f'Projector {n + 1}',
            'quad': [[cx - hw, cy - hh], [cx + hw, cy - hh],
                     [cx + hw, cy + hh], [cx - hw, cy + hh]],
            'resolution': [1920, 1080],
        })
        self.current_proj_idx = n
        self._refresh_proj_list()
        self._set_mode('projection')

    def _rm_projector(self):
        projectors = self.room_data.get('projectors', [])
        if len(projectors) <= 1:
            messagebox.showinfo("Info", "At least one projector is required")
            return
        idx = self.current_proj_idx
        projectors.pop(idx)
        for wins in (self.proj_windows, self.preview_windows):
            if idx in wins:
                try:
                    wins[idx].destroy()
                except tk.TclError:
                    pass
                del wins[idx]
        for attr in ('proj_windows', 'preview_windows'):
            old = getattr(self, attr)
            new_wins = {}
            for k, v in old.items():
                new_wins[k if k < idx else k - 1] = v
            setattr(self, attr, new_wins)
        self.current_proj_idx = min(idx, len(projectors) - 1)
        self._refresh_proj_list()
        self.editor.selected_node = None
        self.editor.redraw()

    def _open_proj(self):
        if self.calibrating:
            return
        idx = self.current_proj_idx
        projectors = self.room_data.get('projectors', [])
        if idx >= len(projectors):
            return
        if not self._win_alive(self.proj_windows.get(idx)):
            self.proj_windows[idx] = ProjectionWindow(self.root, self, idx)
        if not self._win_alive(self.preview_windows.get(idx)):
            self.preview_windows[idx] = PreviewWindow(self.root, self, idx)

    def _open_all_proj(self):
        for i in range(len(self.room_data.get('projectors', []))):
            old = self.current_proj_idx
            self.current_proj_idx = i
            self._open_proj()
            self.current_proj_idx = old

    # ─── Export ───
    def _export_json(self):
        self._save_current_res()
        path = filedialog.asksaveasfilename(
            defaultextension='.json',
            filetypes=[('JSON', '*.json')],
            initialfile='projection_config.json',
        )
        if not path:
            return
        projectors = []
        for i, proj in enumerate(self.room_data.get('projectors', [])):
            quad = proj['quad']
            res = proj.get('resolution', [1920, 1080])
            try:
                H = compute_homography(quad, tuple(res))
                H_inv = np.linalg.inv(H)
            except Exception:
                messagebox.showerror("Export Error",
                    f"P{i+1} の quad が不正です（面積ゼロまたは退化）。\n"
                    f"キャリブレーションをやり直してください。")
                return
            projectors.append({
                'name': proj.get('name', ''),
                'resolution': res,
                'quad': quad,
                'homography': H.tolist(),
                'homography_inverse': H_inv.tolist(),
            })
        export = {
            'room': {
                'boundary': self.room_data['boundary'],
                'obstacles': [
                    {'name': o.get('name', ''), 'polygon': o['polygon']}
                    for o in self.room_data.get('obstacles', [])
                ],
            },
            'projectors': projectors,
            'tile_size': self.tile_size,
        }
        with open(path, 'w') as f:
            json.dump(export, f, indent=2)
        messagebox.showinfo("Export", f"Exported to {path}")

    # ─── Presets ───
    def _save_preset(self):
        name = self._preset_name.get().strip()
        if not name:
            return
        self._save_current_res()
        self.preset_mgr.save(name, self.room_data)
        self._refresh_presets()

    def _load_preset(self):
        name = self._preset_name.get().strip()
        try:
            self.room_data = self.preset_mgr.load(name)
            self.room_data.setdefault('alignment_points', [])
            self.room_data.setdefault('floor_markers', [])
            self.room_data.setdefault('marker_distances', [])
            self.room_data.setdefault('edge_blur_enabled', False)
            self.room_data.setdefault('edge_blur_size', 30)
            self.room_data.setdefault('capture_scale', 1.0)
            self._edge_blur_var.set(bool(self.room_data['edge_blur_enabled']))
            self._edge_blur_size_var.set(str(self.room_data['edge_blur_size']))
            self._capture_scale_var.set(str(self.room_data['capture_scale']))
            # JSON復元: marker_obs のキーを int に変換
            for proj in self.room_data.get('projectors', []):
                obs = proj.get('marker_obs', {})
                if obs:
                    proj['marker_obs'] = {int(k): v for k, v in obs.items()}
            self.tile_size = self.room_data.get('tile_size', 30)
            self.room_data['tile_size'] = self.tile_size
            self._tile_var.set(str(self.tile_size))
            self.current_proj_idx = 0
            self._refresh_proj_list()
            self._refresh_marker_list()
            self._refresh_dist_list()
            self._fit()
        except FileNotFoundError:
            messagebox.showerror("Error", f"Preset '{name}' not found")

    def _load_selected(self):
        sel = self._preset_lb.curselection()
        if sel:
            self._preset_name.set(self._preset_lb.get(sel[0]))
            self._load_preset()

    def _del_preset(self):
        name = self._preset_name.get().strip()
        if name:
            self.preset_mgr.delete(name)
            self._refresh_presets()

    def _refresh_presets(self):
        self._preset_lb.delete(0, tk.END)
        for n in self.preset_mgr.list_presets():
            self._preset_lb.insert(tk.END, n)

    # ─── Actions ───
    def _fit(self):
        self.editor.fit_view()

    def _reset(self):
        self.room_data = copy.deepcopy(DEFAULT_ROOM)
        self.tile_size = 30
        self.room_data['tile_size'] = self.tile_size
        self.current_proj_idx = 0
        self.calibrating = False
        self.positioning = False
        self.position_quad_backup = None
        self.global_rotate_backup = None
        self.marker_calibrating = False
        self.capture_mode = False
        self._start_btn.config(text="\u25b6 Start")
        self.editor.selected_node = None
        self._edge_blur_var.set(bool(self.room_data.get('edge_blur_enabled', False)))
        self._edge_blur_size_var.set(str(self.room_data.get('edge_blur_size', 30)))
        self._capture_scale_var.set(str(self.room_data.get('capture_scale', 1.0)))
        self._refresh_proj_list()
        self._refresh_marker_list()
        self._refresh_dist_list()
        self._fit()

    def on_data_changed(self):
        self._save_current_res()

    def _win_alive(self, win):
        try:
            return win is not None and win.winfo_exists()
        except tk.TclError:
            return False

    # ─── メインループ ───
    def _update(self):
        self.editor.redraw()

        for idx, win in list(self.proj_windows.items()):
            if not self._win_alive(win):
                del self.proj_windows[idx]
                continue
            projectors = self.room_data.get('projectors', [])
            if idx >= len(projectors):
                continue
            proj = projectors[idx]
            res = proj.get('resolution', [1920, 1080])
            try:
                frame = self._render_proj_frame(idx, proj, res)
                win.show_frame(frame)
                self._show_preview(idx, frame)
            except Exception:
                pass

        for pidx in list(self.preview_windows.keys()):
            if not self._win_alive(self.preview_windows.get(pidx)):
                del self.preview_windows[pidx]

        self.root.after(33, self._update)

    def _render_proj_frame(self, idx, proj, res):
        """プロジェクタ1台分の出力フレームを生成"""
        if self.calibrating and idx == self.calib_proj_idx:
            rw, rh = max(320, res[0] // 2), max(240, res[1] // 2)
            room_pts = self.get_calib_room_points()
            labels = [f"({int(p[0])},{int(p[1])})" for p in room_pts]
            return render_calibration_frame(
                (rw, rh), self.calib_marker_positions[self.calib_proj_idx],
                self.calib_selected_marker, labels)

        if self.marker_calibrating and idx == self.marker_calib_proj_idx:
            rw, rh = max(320, res[0] // 2), max(240, res[1] // 2)
            markers = self.room_data.get('floor_markers', [])
            positions = []
            labels = []
            for i in range(len(markers)):
                pos = self.marker_calib_positions.get(i, [0.5, 0.5])
                positions.append(pos)
                active = i in self.marker_calib_active
                labels.append(f"{markers[i]['name']}" + (" *" if active else " (skip)"))
            return render_calibration_frame(
                (rw, rh), positions, self.marker_calib_selected, labels)

        rw = max(160, res[0] // 2)
        rh = max(120, res[1] // 2)
        if self.capture_mode and self.capture_window_info:
            captured = capture_window(self.capture_window_info)
            if captured is not None:
                frame = render_capture_frame(
                    self.room_data, captured, proj['quad'], (rw, rh))
            else:
                frame = render_frame(self.room_data, proj['quad'], (rw, rh))
        else:
            frame = render_frame(self.room_data, proj['quad'], (rw, rh))
        self._add_frame_overlays(frame, idx, proj, rw, rh)
        return frame

    def _add_frame_overlays(self, frame, idx, proj, rw, rh):
        """フレームにモード表示やマーカーのオーバーレイを追加"""
        if self.positioning and (idx == self.position_proj_idx or self.position_mode == 'global_rotate'):
            msg = {'move': 'MOVE: Drag alignment marker',
                   'rotate': 'ROTATE: Drag left/right',
                   'scale': 'SCALE: Drag up/down',
                   'global_rotate': 'GLOBAL ROTATE: Drag left/right'}.get(self.position_mode, 'ADJUST')
            cv2.putText(frame, f"{msg} | Enter=Apply, Esc=Cancel",
                        (10, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.55,
                        (0, 255, 255), 2, cv2.LINE_AA)


    def _show_preview(self, idx, frame):
        pw = self.preview_windows.get(idx)
        if self._win_alive(pw):
            pw.show_frame(frame)

    def run(self):
        self.root.mainloop()


