"""App のキャリブレーション・ポジショニング・マーカー・キャプチャ関連メソッド"""
import tkinter as tk
from tkinter import messagebox
import cv2
import numpy as np

from alignment import align_projectors
from geometry import transform_point
from window_capture import list_windows


class CalibrationMixin:
    """キャリブレーション・ポジショニング・マーカー・キャプチャモードの機能を提供するMixin"""

    # ─── Calibration ───
    def get_calib_room_points(self):
        """キャリブレーション矩形の4隅をroom座標で返す（部屋中心に配置）"""
        ts = self.tile_size
        if ts <= 0:
            ts = 30
        try:
            tw = int(self._calib_tw.get())
            th = int(self._calib_th.get())
        except ValueError:
            tw, th = 10, 8
        w = tw * ts
        h = th * ts
        b = self.room_data['boundary']
        cx = sum(p[0] for p in b) / len(b)
        cy = sum(p[1] for p in b) / len(b)
        return [[cx - w/2, cy - h/2], [cx + w/2, cy - h/2],
                [cx + w/2, cy + h/2], [cx - w/2, cy + h/2]]

    def _start_calibration(self):
        idx = self.current_proj_idx
        projectors = self.room_data.get('projectors', [])
        if idx >= len(projectors):
            return
        self._open_proj()
        self.calibrating = True
        self.calib_proj_idx = idx
        self.calib_selected_marker = -1
        if idx not in self.calib_marker_positions:
            self.calib_marker_positions[idx] = [
                [0.15, 0.15],
                [0.85, 0.15],
                [0.85, 0.85],
                [0.15, 0.85],
            ]
        self.editor.redraw()

    def finish_calibration(self):
        """マーカー位置 + タイル座標からホモグラフィを計算してquadを更新
        形状（台形歪み）のみ取得し、位置は部屋中心に配置する"""
        proj = self.room_data['projectors'][self.calib_proj_idx]
        pw, ph = proj['resolution']

        proj_pts = np.float32([(m[0] * pw, m[1] * ph) for m in self.calib_marker_positions[self.calib_proj_idx]])
        room_pts = np.float32(self.get_calib_room_points())

        H = cv2.getPerspectiveTransform(room_pts, proj_pts)
        if H is None:
            messagebox.showerror("Error", "Calibration failed")
            self.calibrating = False
            return

        H_inv = np.linalg.inv(H)
        corners = [(0, 0), (pw, 0), (pw, ph), (0, ph)]
        new_quad = [list(transform_point(c, H_inv)) for c in corners]

        b = self.room_data['boundary']
        room_cx = sum(p[0] for p in b) / len(b)
        room_cy = sum(p[1] for p in b) / len(b)
        quad_cx = sum(p[0] for p in new_quad) / 4
        quad_cy = sum(p[1] for p in new_quad) / 4
        dx = room_cx - quad_cx
        dy = room_cy - quad_cy
        proj['quad'] = [[p[0] + dx, p[1] + dy] for p in new_quad]

        self.calibrating = False
        self._set_mode('projection')
        self.editor.redraw()

    # ─── Positioning / Rotate / Scale ───
    def _start_adjust(self, mode):
        idx = self.current_proj_idx
        projectors = self.room_data.get('projectors', [])
        if idx >= len(projectors):
            return
        self._open_proj()
        self.positioning = True
        self.position_mode = mode
        self.position_proj_idx = idx
        self.position_quad_backup = [list(p) for p in projectors[idx]['quad']]
        self.editor.redraw()

    def _start_positioning(self):
        self._start_adjust('move')

    def _start_rotate(self):
        self._start_adjust('rotate')

    def _start_scale(self):
        self._start_adjust('scale')

    def _start_global_rotate(self):
        projectors = self.room_data.get('projectors', [])
        if len(projectors) < 2:
            return
        self._open_proj()
        self.positioning = True
        self.position_mode = 'global_rotate'
        self.position_proj_idx = self.current_proj_idx
        self.global_rotate_backup = [[list(p) for p in proj['quad']] for proj in projectors]
        self.position_quad_backup = self.global_rotate_backup[self.current_proj_idx]
        self.editor.redraw()

    def finish_positioning(self):
        self.positioning = False
        self.position_quad_backup = None
        self.global_rotate_backup = None
        self.editor.redraw()

    def cancel_positioning(self):
        if self.global_rotate_backup is not None:
            projectors = self.room_data.get('projectors', [])
            for i, proj in enumerate(projectors):
                if i < len(self.global_rotate_backup):
                    proj['quad'] = self.global_rotate_backup[i]
        elif self.position_quad_backup is not None:
            proj = self.room_data['projectors'][self.position_proj_idx]
            proj['quad'] = self.position_quad_backup
        self.positioning = False
        self.position_quad_backup = None
        self.global_rotate_backup = None
        self.editor.redraw()

    # ─── Alignment ───
    def _add_align_point(self):
        b = self.room_data['boundary']
        cx = sum(p[0] for p in b) / len(b)
        cy = sum(p[1] for p in b) / len(b)
        self.room_data.setdefault('alignment_points', []).append([cx, cy])
        self.editor.redraw()

    # ─── Floor Markers ───
    def _add_floor_marker(self):
        markers = self.room_data.setdefault('floor_markers', [])
        n = len(markers) + 1
        markers.append({'name': f'M{n}', 'pos': None})
        self._refresh_marker_list()

    def _rm_floor_marker(self):
        markers = self.room_data.get('floor_markers', [])
        if markers:
            markers.pop()
            self._refresh_marker_list()
            self.editor.redraw()

    def _refresh_marker_list(self):
        self._fm_lb.delete(0, 'end')
        markers = self.room_data.get('floor_markers', [])
        projectors = self.room_data.get('projectors', [])
        for i, m in enumerate(markers):
            obs_projs = []
            for pi, proj in enumerate(projectors):
                if i in proj.get('marker_obs', {}):
                    obs_projs.append(f'P{pi+1}')
            obs_str = ','.join(obs_projs) if obs_projs else '-'
            self._fm_lb.insert('end', f"{m['name']} [{obs_str}]")

    def _on_fm_select(self, event=None):
        pass

    def _add_marker_dist(self):
        try:
            fi = int(self._dm_from.get()) - 1
            ti = int(self._dm_to.get()) - 1
            d = float(self._dm_dist.get())
        except ValueError:
            return
        markers = self.room_data.get('floor_markers', [])
        if fi < 0 or ti < 0 or fi >= len(markers) or ti >= len(markers) or fi == ti or d <= 0:
            return
        dists = self.room_data.setdefault('marker_distances', [])
        key = (min(fi, ti), max(fi, ti))
        dists[:] = [dd for dd in dists if (min(dd[0], dd[1]), max(dd[0], dd[1])) != key]
        dists.append([fi, ti, d])
        self._refresh_dist_list()

    def _rm_marker_dist(self):
        sel = self._dist_lb.curselection()
        if sel:
            dists = self.room_data.get('marker_distances', [])
            if sel[0] < len(dists):
                dists.pop(sel[0])
                self._refresh_dist_list()

    def _refresh_dist_list(self):
        self._dist_lb.delete(0, 'end')
        markers = self.room_data.get('floor_markers', [])
        for d in self.room_data.get('marker_distances', []):
            fi, ti, dist = d
            fn = markers[fi]['name'] if fi < len(markers) else f'M{fi+1}'
            tn = markers[ti]['name'] if ti < len(markers) else f'M{ti+1}'
            self._dist_lb.insert('end', f"{fn}\u2194{tn}: {dist}cm")

    # ─── Marker Calibration (per-projector) ───
    def _start_marker_calibration(self):
        markers = self.room_data.get('floor_markers', [])
        if not markers:
            messagebox.showinfo("Info", "先にマーカーを追加してください")
            return
        idx = self.current_proj_idx
        projectors = self.room_data.get('projectors', [])
        if idx >= len(projectors):
            return
        self._open_proj()
        self.marker_calibrating = True
        self.marker_calib_proj_idx = idx
        self.marker_calib_selected = -1
        existing = projectors[idx].get('marker_obs', {})
        self.marker_calib_positions = {}
        self.marker_calib_active = set()
        n = len(markers)
        for i in range(n):
            if i in existing:
                self.marker_calib_positions[i] = list(existing[i])
                self.marker_calib_active.add(i)
            else:
                nx = 0.2 + 0.6 * i / max(1, n - 1)
                self.marker_calib_positions[i] = [nx, 0.5]
        self.editor.redraw()

    def _finish_marker_calibration(self):
        """観測データをプロジェクタに保存"""
        proj = self.room_data['projectors'][self.marker_calib_proj_idx]
        obs = {}
        for mi in self.marker_calib_active:
            obs[mi] = list(self.marker_calib_positions[mi])
        proj['marker_obs'] = obs
        self.marker_calibrating = False
        self.marker_calib_selected = -1
        self._refresh_marker_list()
        self.editor.redraw()
        n = len(obs)
        pi = self.marker_calib_proj_idx + 1
        print(f"[Marker Calib] P{pi}: {n} markers observed: {obs}")

    def _cancel_marker_calibration(self):
        self.marker_calibrating = False
        self.marker_calib_selected = -1
        self.editor.redraw()

    # ─── Align Projectors ───
    def _align_projectors(self):
        """マーカー観測でプロジェクタ間の位置を合わせる。"""
        # 元の quad を保存（Flip で復元するため）
        projectors = self.room_data.get('projectors', [])
        self._align_quad_backup = [[list(p) for p in proj['quad']] for proj in projectors]
        self._align_flip = False
        self._run_alignment(flip=False)

    def _flip_alignment(self):
        """アライメント結果を反転（0共有マーカー時の2解切替）。
        quad を元に戻してから逆の解で再計算する。"""
        if not hasattr(self, '_align_quad_backup') or self._align_quad_backup is None:
            messagebox.showinfo("Info", "先にAlign Projectorsを実行してください")
            return
        # quad を復元
        projectors = self.room_data.get('projectors', [])
        for i, proj in enumerate(projectors):
            if i < len(self._align_quad_backup):
                proj['quad'] = [list(p) for p in self._align_quad_backup[i]]
        self._align_flip = not self._align_flip
        self._run_alignment(flip=self._align_flip)

    def _run_alignment(self, flip):
        try:
            result = align_projectors(self.room_data, flip=flip)
        except ValueError as e:
            messagebox.showinfo("Info", str(e))
            return

        self._set_mode('projection')
        self.editor.redraw()

        ref_idx = result['ref_idx']
        aligned = result['aligned']
        total = result['total']
        unplaced = result['unplaced']
        errors = result['errors']
        suggestions = result['suggestions']

        flip_str = " [Flip]" if flip else ""
        msg = f"{aligned}/{total}台のプロジェクタを調整しました{flip_str} (参照: P{ref_idx+1})"
        if unplaced:
            msg += f"\n位置不明マーカー: {', '.join(f'M{m+1}' for m in sorted(unplaced))}"
        if errors:
            msg += "\n\n" + "\n".join(errors)
        if suggestions:
            msg += "\n\n【改善案】\n" + "\n".join(suggestions)

        messagebox.showinfo("Align Result", msg)

    # ─── Capture Mode ───
    def _select_capture_window(self):
        windows = list_windows()
        if not windows:
            messagebox.showinfo("Info",
                "ウィンドウが見つかりません。\n"
                "pip3 install pyobjc-framework-Quartz\n"
                "でインストールしてください。")
            return
        dialog = tk.Toplevel(self.root)
        dialog.title("Select Window")
        dialog.geometry("500x350")
        dialog.configure(bg='#2b2b2b')
        lb = tk.Listbox(dialog, bg='#333', fg='#ddd', selectbackground='#555')
        lb.pack(fill=tk.BOTH, expand=True, padx=8, pady=8)
        for w in windows:
            lb.insert('end', w['display'])
        def on_select():
            sel = lb.curselection()
            if sel:
                self.capture_window_info = windows[sel[0]]
                self._capture_label.config(text=self.capture_window_info['display'])
            dialog.destroy()
        tk.Button(dialog, text="Select", command=on_select).pack(pady=4)

    def _toggle_capture(self):
        if self.capture_mode:
            self.capture_mode = False
            self._start_btn.config(text="\u25b6 Start")
        else:
            if not self.capture_window_info:
                messagebox.showinfo("Info", "先にウィンドウを選択してください")
                return
            self.capture_mode = True
            self._start_btn.config(text="\u25a0 Stop")
