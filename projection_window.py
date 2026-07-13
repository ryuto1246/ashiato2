"""プロジェクタ出力ウィンドウ（キャリブレーション・アライメント操作含む）"""
import tkinter as tk
import math
import numpy as np
from PIL import Image, ImageTk

from geometry import compute_homography, transform_point


class ProjWindowBase(tk.Toplevel):
    """投影ウィンドウの共通基底クラス（キャリブレーション＋アライメント操作）"""
    def __init__(self, parent, app, proj_idx):
        super().__init__(parent)
        self.app = app
        self.proj_idx = proj_idx
        self.configure(bg='black')
        self.canvas = tk.Canvas(self, bg='black', highlightthickness=0)
        self.canvas.pack(fill=tk.BOTH, expand=True)
        self._photo = None
        self._render_size = (960, 540)
        self._drag_mode = None   # 'calib' | 'align' | 'move' | 'rotate' | 'scale'
        self._align_selected = -1
        self._pos_backup_quad = None
        self._drag_start = None  # (cx, cy) for rotate/scale

        self.canvas.bind('<Button-1>', self._on_press)
        self.canvas.bind('<B1-Motion>', self._on_drag)
        self.canvas.bind('<ButtonRelease-1>', self._on_release)
        self.canvas.bind('<Button-3>', self._on_right_click)
        self.bind('<Return>', self._on_enter)
        self.bind('<Escape>', self._on_esc)

    # ─── マウスイベント ───
    def _on_press(self, event):
        self._drag_mode = None
        # キャリブレーション優先
        if self.app.calibrating and self.app.calib_proj_idx == self.proj_idx:
            cw = max(1, self.canvas.winfo_width())
            ch = max(1, self.canvas.winfo_height())
            best_i, best_d = -1, 50
            for i, (mx, my) in enumerate(self.app.calib_marker_positions[self.app.calib_proj_idx]):
                d = math.hypot(event.x - mx * cw, event.y - my * ch)
                if d < best_d:
                    best_i, best_d = i, d
            self.app.calib_selected_marker = best_i
            if best_i >= 0:
                self._drag_mode = 'calib'
            return

        # マーカーキャリブレーション（ドラッグ式、shape calibrationと同様）
        if self.app.marker_calibrating and self.app.marker_calib_proj_idx == self.proj_idx:
            cw = max(1, self.canvas.winfo_width())
            ch = max(1, self.canvas.winfo_height())
            markers = self.app.room_data.get('floor_markers', [])
            best_i, best_d = -1, 50
            for i in range(len(markers)):
                pos = self.app.marker_calib_positions.get(i, [0.5, 0.5])
                d = math.hypot(event.x - pos[0] * cw, event.y - pos[1] * ch)
                if d < best_d:
                    best_i, best_d = i, d
            self.app.marker_calib_selected = best_i
            if best_i >= 0:
                self.app.marker_calib_active.add(best_i)
                self._drag_mode = 'marker_calib'
            return

        # ポジショニングモード
        if self.app.positioning and (self.app.position_proj_idx == self.proj_idx
                                     or self.app.position_mode == 'global_rotate'):
            mode = self.app.position_mode
            if mode == 'move':
                ai = self._find_nearest_align(event.x, event.y)
                if ai >= 0:
                    self._align_selected = ai
                    self._pos_backup_quad = self.app.position_quad_backup
                    self._drag_mode = 'move'
            elif mode in ('rotate', 'scale', 'global_rotate'):
                self._pos_backup_quad = self.app.position_quad_backup
                self._drag_start = (event.x, event.y)
                self._drag_mode = mode
            return

        # 通常モード: アライメントマーカーを移動
        ai = self._find_nearest_align(event.x, event.y)
        if ai >= 0:
            self._align_selected = ai
            self._drag_mode = 'align'

    def _on_drag(self, event):
        if self._drag_mode == 'calib':
            idx = self.app.calib_selected_marker
            if idx < 0:
                return
            cw = max(1, self.canvas.winfo_width())
            ch = max(1, self.canvas.winfo_height())
            nx = max(0.01, min(0.99, event.x / cw))
            ny = max(0.01, min(0.99, event.y / ch))
            self.app.calib_marker_positions[self.app.calib_proj_idx][idx] = [nx, ny]
        elif self._drag_mode == 'marker_calib':
            idx = self.app.marker_calib_selected
            if idx < 0:
                return
            cw = max(1, self.canvas.winfo_width())
            ch = max(1, self.canvas.winfo_height())
            nx = max(0.01, min(0.99, event.x / cw))
            ny = max(0.01, min(0.99, event.y / ch))
            self.app.marker_calib_positions[idx] = [nx, ny]
        elif self._drag_mode == 'move':
            self._drag_position(event)
        elif self._drag_mode == 'rotate':
            self._drag_rotate(event)
        elif self._drag_mode == 'global_rotate':
            self._drag_global_rotate(event)
        elif self._drag_mode == 'scale':
            self._drag_scale(event)
        elif self._drag_mode == 'align':
            room_pt = self._canvas_to_room(event.x, event.y)
            if room_pt is not None and self._align_selected >= 0:
                align_pts = self.app.room_data.get('alignment_points', [])
                if self._align_selected < len(align_pts):
                    align_pts[self._align_selected] = [float(room_pt[0]), float(room_pt[1])]

    def _drag_position(self, event):
        """ポジショニング: バックアップquadのHでカーソル位置をroom座標に変換し、
        アライメントマーカーのroom座標との差分でquad全体をオフセット"""
        ai = self._align_selected
        align_pts = self.app.room_data.get('alignment_points', [])
        if ai < 0 or ai >= len(align_pts) or self._pos_backup_quad is None:
            return
        try:
            H_bk = compute_homography(self._pos_backup_quad, self._render_size)
            H_bk_inv = np.linalg.inv(H_bk)
        except Exception:
            return
        cw = max(1, self.canvas.winfo_width())
        ch = max(1, self.canvas.winfo_height())
        rw, rh = self._render_size
        rx = event.x / cw * rw
        ry = event.y / ch * rh
        cursor_room = transform_point((rx, ry), H_bk_inv)
        ax, ay = align_pts[ai]
        dx = ax - cursor_room[0]
        dy = ay - cursor_room[1]
        proj = self.app.room_data['projectors'][self.app.position_proj_idx]
        proj['quad'] = [[p[0] + dx, p[1] + dy] for p in self._pos_backup_quad]

    def _drag_rotate(self, event):
        """横ドラッグで回転"""
        if self._pos_backup_quad is None or self._drag_start is None:
            return
        dx = event.x - self._drag_start[0]
        cw = max(1, self.canvas.winfo_width())
        angle = dx / cw * math.pi
        self._apply_transform_around_center(math.cos(angle), -math.sin(angle),
                                            math.sin(angle), math.cos(angle))

    def _drag_global_rotate(self, event):
        """全プロジェクタのquadをまとめて回転（横ドラッグ）"""
        if self.app.global_rotate_backup is None or self._drag_start is None:
            return
        dx = event.x - self._drag_start[0]
        cw = max(1, self.canvas.winfo_width())
        angle = dx / cw * math.pi
        cos_a, sin_a = math.cos(angle), math.sin(angle)

        # 全quadの重心を回転中心とする
        all_pts = []
        for quad in self.app.global_rotate_backup:
            all_pts.extend(quad)
        cx = sum(p[0] for p in all_pts) / len(all_pts)
        cy = sum(p[1] for p in all_pts) / len(all_pts)

        projectors = self.app.room_data.get('projectors', [])
        for i, proj in enumerate(projectors):
            if i >= len(self.app.global_rotate_backup):
                break
            new_quad = []
            for p in self.app.global_rotate_backup[i]:
                rx, ry = p[0] - cx, p[1] - cy
                new_quad.append([cx + cos_a * rx - sin_a * ry,
                                 cy + sin_a * rx + cos_a * ry])
            proj['quad'] = new_quad

    def _drag_scale(self, event):
        """縦ドラッグで拡大縮小（上=拡大, 下=縮小）"""
        if self._pos_backup_quad is None or self._drag_start is None:
            return
        dy = self._drag_start[1] - event.y
        ch = max(1, self.canvas.winfo_height())
        factor = 1.0 + dy / ch * 2.0
        factor = max(0.1, min(5.0, factor))
        self._apply_transform_around_center(factor, 0, 0, factor)

    def _apply_transform_around_center(self, a, b, c, d):
        """バックアップquadの重心を中心に2x2行列 [[a,b],[c,d]] を適用"""
        quad = self._pos_backup_quad
        cx = sum(p[0] for p in quad) / 4
        cy = sum(p[1] for p in quad) / 4
        new_quad = []
        for p in quad:
            rx, ry = p[0] - cx, p[1] - cy
            new_quad.append([cx + a * rx + b * ry, cy + c * rx + d * ry])
        proj = self.app.room_data['projectors'][self.app.position_proj_idx]
        proj['quad'] = new_quad

    def _on_release(self, event):
        self._drag_mode = None
        self._drag_start = None

    def _on_right_click(self, event):
        """マーカーキャリブレーション: 右クリックで観測対象をトグル"""
        if not (self.app.marker_calibrating and self.app.marker_calib_proj_idx == self.proj_idx):
            return
        cw = max(1, self.canvas.winfo_width())
        ch = max(1, self.canvas.winfo_height())
        markers = self.app.room_data.get('floor_markers', [])
        best_i, best_d = -1, 50
        for i in range(len(markers)):
            pos = self.app.marker_calib_positions.get(i, [0.5, 0.5])
            d = math.hypot(event.x - pos[0] * cw, event.y - pos[1] * ch)
            if d < best_d:
                best_i, best_d = i, d
        if best_i >= 0:
            if best_i in self.app.marker_calib_active:
                self.app.marker_calib_active.discard(best_i)
            else:
                self.app.marker_calib_active.add(best_i)

    def _on_enter(self, event=None):
        if self.app.calibrating and self.app.calib_proj_idx == self.proj_idx:
            self.app.finish_calibration()
        elif self.app.marker_calibrating and self.app.marker_calib_proj_idx == self.proj_idx:
            self.app._finish_marker_calibration()
        elif self.app.positioning and (self.app.position_proj_idx == self.proj_idx
                                       or self.app.position_mode == 'global_rotate'):
            self.app.finish_positioning()

    def _on_esc(self, event=None):
        if self.app.calibrating and self.app.calib_proj_idx == self.proj_idx:
            self.app.calibrating = False
            self.app.editor.redraw()
        elif self.app.marker_calibrating and self.app.marker_calib_proj_idx == self.proj_idx:
            self.app._cancel_marker_calibration()
        elif self.app.positioning and (self.app.position_proj_idx == self.proj_idx
                                       or self.app.position_mode == 'global_rotate'):
            self.app.cancel_positioning()

    # ─── アライメントマーカー検索・座標変換 ───
    def _find_nearest_align(self, cx, cy):
        """Canvas座標に最も近いアライメントポイントのインデックスを返す"""
        align_pts = self.app.room_data.get('alignment_points', [])
        if not align_pts:
            return -1
        projectors = self.app.room_data.get('projectors', [])
        if self.proj_idx >= len(projectors):
            return -1
        proj = projectors[self.proj_idx]
        if len(proj.get('quad', [])) != 4:
            return -1
        try:
            H = compute_homography(proj['quad'], self._render_size)
        except Exception:
            return -1
        cw = max(1, self.canvas.winfo_width())
        ch = max(1, self.canvas.winfo_height())
        rw, rh = self._render_size
        best_i, best_d = -1, 35
        for i, apt in enumerate(align_pts):
            rpt = transform_point(apt, H)
            scx = rpt[0] / rw * cw
            scy = rpt[1] / rh * ch
            d = math.hypot(cx - scx, cy - scy)
            if d < best_d:
                best_i, best_d = i, d
        return best_i

    def _canvas_to_room(self, cx, cy):
        """Canvas pixel座標 → room座標（逆ホモグラフィ）"""
        projectors = self.app.room_data.get('projectors', [])
        if self.proj_idx >= len(projectors):
            return None
        proj = projectors[self.proj_idx]
        if len(proj.get('quad', [])) != 4:
            return None
        cw = max(1, self.canvas.winfo_width())
        ch = max(1, self.canvas.winfo_height())
        rw, rh = self._render_size
        rx = cx / cw * rw
        ry = cy / ch * rh
        try:
            H = compute_homography(proj['quad'], (rw, rh))
            H_inv = np.linalg.inv(H)
            return transform_point((rx, ry), H_inv)
        except Exception:
            return None

    # ─── フレーム表示 ───
    def show_frame(self, frame_rgb):
        self._render_size = (frame_rgb.shape[1], frame_rgb.shape[0])
        img = Image.fromarray(frame_rgb)
        cw = max(1, self.canvas.winfo_width())
        ch = max(1, self.canvas.winfo_height())
        img = img.resize((cw, ch), Image.NEAREST)
        self._photo = ImageTk.PhotoImage(img)
        self.canvas.delete('all')
        self.canvas.create_image(0, 0, anchor='nw', image=self._photo)


class ProjectionWindow(ProjWindowBase):
    """プロジェクタ出力用ウィンドウ（フルスクリーン対応）"""
    def __init__(self, parent, app, proj_idx):
        super().__init__(parent, app, proj_idx)
        projectors = app.room_data.get('projectors', [])
        name = projectors[proj_idx]['name'] if proj_idx < len(projectors) else f'P{proj_idx+1}'
        self.title(f"{name} — F11: Fullscreen")
        self.geometry("960x540")
        self.bind('<F11>', self._toggle_fs)
        self.bind('f', self._toggle_fs)

    def _toggle_fs(self, event=None):
        self.attributes('-fullscreen', not self.attributes('-fullscreen'))

    def _on_esc(self, event=None):
        if self.app.calibrating and self.app.calib_proj_idx == self.proj_idx:
            self.app.calibrating = False
            self.app.editor.redraw()
        elif self.app.marker_calibrating and self.app.marker_calib_proj_idx == self.proj_idx:
            self.app._cancel_marker_calibration()
        elif self.app.positioning and (self.app.position_proj_idx == self.proj_idx
                                       or self.app.position_mode == 'global_rotate'):
            self.app.cancel_positioning()
        else:
            self.attributes('-fullscreen', False)


class PreviewWindow(ProjWindowBase):
    """PC画面で投影内容を確認するためのプレビューウィンドウ"""
    def __init__(self, parent, app, proj_idx):
        super().__init__(parent, app, proj_idx)
        projectors = app.room_data.get('projectors', [])
        name = projectors[proj_idx]['name'] if proj_idx < len(projectors) else f'P{proj_idx+1}'
        self.title(f"[Preview] {name}")
        self.geometry("640x360")
