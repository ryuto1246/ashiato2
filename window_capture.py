"""ウィンドウキャプチャモジュール (macOS)
Quartz (pyobjc) > screencapture の順で試行
"""
import numpy as np
import cv2
import subprocess
import tempfile
import os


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
