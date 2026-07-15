"""ウィンドウキャプチャモジュール (macOS)
Quartz (pyobjc) > screencapture の順で試行
"""
import numpy as np
import cv2
import subprocess
import tempfile
import os


def list_display_bounds():
    """全アクティブディスプレイの矩形 [(x, y, w, h, is_primary), ...] を返す。
    Quartz が使えないなら []。"""
    try:
        import Quartz
    except ImportError:
        return []
    try:
        err, display_ids, count = Quartz.CGGetActiveDisplayList(32, None, None)
        if err or not count:
            return []
        result = []
        for did in display_ids[:count]:
            b = Quartz.CGDisplayBounds(did)
            x, y = int(b.origin.x), int(b.origin.y)
            w, h = int(b.size.width), int(b.size.height)
            is_primary = bool(Quartz.CGDisplayIsMain(did))
            # 物理ピクセル寸法も取得（HiDPI 判定用）
            try:
                px_w = int(Quartz.CGDisplayPixelsWide(did))
                px_h = int(Quartz.CGDisplayPixelsHigh(did))
            except Exception:
                px_w, px_h = w, h
            result.append((x, y, w, h, is_primary, px_w, px_h))
        return result
    except Exception:
        return []


def get_display_bounds_for_point(px, py):
    """点 (px, py) を含むディスプレイの矩形 (x, y, w, h) を返す。
    Quartz が使えない/該当ディスプレイなしなら None。
    座標系: 全ディスプレイをまたぐグローバル座標（プライマリ左上=0,0）。"""
    for x, y, w, h, _, _, _ in list_display_bounds():
        if x <= px < x + w and y <= py < y + h:
            return (x, y, w, h)
    return None


def list_windows():
    """画面上のウィンドウ一覧を返す"""
    try:
        import Quartz
        options = (Quartz.kCGWindowListOptionOnScreenOnly |
                   Quartz.kCGWindowListExcludeDesktopElements)
        windows = Quartz.CGWindowListCopyWindowInfo(options, Quartz.kCGNullWindowID)
        result = []
        seen = set()
        for w in windows:
            owner = w.get('kCGWindowOwnerName', '')
            title = w.get('kCGWindowName', '') or ''
            wid = int(w.get('kCGWindowNumber', 0))
            layer = int(w.get('kCGWindowLayer', 0))
            bounds = w.get('kCGWindowBounds', {})
            bw = int(bounds.get('Width', 0))
            bh = int(bounds.get('Height', 0))
            if owner and wid and layer == 0 and bw > 50 and bh > 50:
                key = (owner, title)
                if key not in seen:
                    seen.add(key)
                    display = owner
                    if title:
                        display += f" — {title}"
                    result.append({
                        'id': wid,
                        'display': display,
                        'app': owner,
                        'title': title,
                    })
        return result
    except ImportError:
        return []


def capture_window(window_info):
    """ウィンドウをキャプチャしてRGB numpy arrayで返す"""
    wid = window_info.get('id', 0)
    if wid:
        img = _capture_quartz(wid)
        if img is not None:
            return img
        return _capture_screencapture(wid)
    return None


def _capture_quartz(window_id):
    try:
        import Quartz.CoreGraphics as CG
        image = CG.CGWindowListCreateImage(
            CG.CGRectNull,
            CG.kCGWindowListOptionIncludingWindow,
            window_id,
            CG.kCGWindowImageBoundsIgnoreFraming | CG.kCGWindowImageNominalResolution
        )
        if image is None:
            return None
        width = CG.CGImageGetWidth(image)
        height = CG.CGImageGetHeight(image)
        bpr = CG.CGImageGetBytesPerRow(image)
        provider = CG.CGImageGetDataProvider(image)
        data = CG.CGDataProviderCopyData(provider)
        arr = np.frombuffer(data, dtype=np.uint8)
        arr = arr.reshape((height, bpr // 4, 4))[:, :width, :]
        return cv2.cvtColor(arr, cv2.COLOR_BGRA2RGB)
    except Exception:
        return None


_tmp_path = os.path.join(tempfile.gettempdir(), 'ashiato_capture.png')


def _capture_screencapture(window_id):
    try:
        subprocess.run(
            ['screencapture', '-l', str(window_id), '-x', '-o', _tmp_path],
            capture_output=True, timeout=3
        )
        img = cv2.imread(_tmp_path)
        if img is not None:
            return cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
    except Exception:
        pass
    return None
