import numpy as np
import cv2
import math
from geometry import compute_homography, transform_point, transform_points, point_in_polygon


def render_frame(room_data, projection_quad, render_size):
    """1台のプロジェクタ向け出力フレームを生成 (RGB)"""
    w, h = render_size
    frame = np.zeros((h, w, 3), dtype=np.uint8)

    if len(projection_quad) != 4:
        return frame

    if _quad_area(projection_quad) < 1e-6:
        _draw_warning(frame, "Quad too small", w, h)
        return frame

    try:
        H = compute_homography(projection_quad, render_size)
    except cv2.error:
        _draw_warning(frame, "Invalid quad shape", w, h)
        return frame

    _draw_grid(frame, room_data, H, w, h)

    blur_on = bool(room_data.get('edge_blur_enabled'))

    # blur OFF 時は従来通り「マスク → オーバーレイ」順（オーバーレイは非クリップ）。
    # blur ON 時はオーバーレイもフェード対象にするため描画後にマスク適用。
    if not blur_on:
        mask = _build_mask(room_data, H, w, h)
        frame = cv2.bitwise_and(frame, frame, mask=mask)
        mask_any = bool(np.any(mask))

    bp = transform_points(room_data['boundary'], H)
    if len(bp) >= 3:
        pts = _to_clamped_polygon(bp)
        cv2.polylines(frame, [pts], True, (180, 180, 180), 2, cv2.LINE_AA)

    for obs in room_data.get('obstacles', []):
        op = transform_points(obs['polygon'], H)
        if len(op) >= 3:
            pts = _to_clamped_polygon(op)
            cv2.polylines(frame, [pts], True, (255, 80, 80), 2, cv2.LINE_AA)

    for apt in room_data.get('alignment_points', []):
        _draw_alignment_cross(frame, apt, H, w, h)

    if blur_on:
        frame, mask_any = _apply_boundary_mask(frame, room_data, H, w, h)

    if not mask_any:
        _draw_warning(frame, "Boundary outside projection area", w, h)

    return frame


def _apply_boundary_mask(frame, room_data, H, w, h):
    """boundary マスクをフレームに適用する。
    edge_blur_enabled が True のときはソフトエッジ (アルファ乗算)、
    そうでなければ従来通りバイナリマスク (bitwise_and)。
    戻り値: (masked_frame, mask_has_content)"""
    if room_data.get('edge_blur_enabled'):
        blur_size = float(room_data.get('edge_blur_size', 30) or 0)
        alpha = _build_soft_alpha(room_data, H, w, h, blur_size)
        if alpha is None:
            return frame, False
        frame = (frame.astype(np.float32) * alpha[..., None]).astype(np.uint8)
        return frame, bool(np.any(alpha > 0))

    mask = _build_mask(room_data, H, w, h)
    frame = cv2.bitwise_and(frame, frame, mask=mask)
    return frame, bool(np.any(mask))


def render_calibration_frame(render_size, marker_positions, selected_idx, room_labels):
    """キャリブレーション: ドラッグ可能なマーカーを表示
    marker_positions: [(nx, ny), ...] 正規化座標 0-1
    selected_idx: 選択中マーカー (-1=なし)
    room_labels: 各マーカーの床座標ラベル
    """
    w, h = render_size
    frame = np.zeros((h, w, 3), dtype=np.uint8)
    s_unit = min(w, h)

    for i, (nx, ny) in enumerate(marker_positions):
        px, py = int(nx * w), int(ny * h)
        is_sel = (i == selected_idx)
        s = s_unit // 20

        # チェッカーボード型マーカー（対角象限を塗り分け）
        bright = (0, 255, 255) if is_sel else (220, 220, 220)
        dim = (0, 100, 100) if is_sel else (80, 80, 80)
        cv2.rectangle(frame, (px - s, py - s), (px, py), bright, -1)     # TL
        cv2.rectangle(frame, (px, py), (px + s, py + s), bright, -1)     # BR
        cv2.rectangle(frame, (px, py - s), (px + s, py), dim, -1)        # TR
        cv2.rectangle(frame, (px - s, py), (px, py + s), dim, -1)        # BL
        # 外枠
        cv2.rectangle(frame, (px - s, py - s), (px + s, py + s), bright, 1)
        # 中心の細い十字（1px）
        cv2.line(frame, (px - s, py), (px + s, py), (0, 0, 0), 1)
        cv2.line(frame, (px, py - s), (px, py + s), (0, 0, 0), 1)

        # 番号
        label_color = (0, 255, 255) if is_sel else (200, 200, 200)
        cv2.putText(frame, str(i + 1), (px + s + 6, py - 6),
                    cv2.FONT_HERSHEY_SIMPLEX, 1.5, label_color, 2, cv2.LINE_AA)
        # 床座標ラベル
        if i < len(room_labels):
            cv2.putText(frame, room_labels[i], (px + s + 6, py + 24),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, label_color, 1, cv2.LINE_AA)

    # 操作説明
    cv2.putText(frame, "Drag markers to tile corners", (20, 35),
                cv2.FONT_HERSHEY_SIMPLEX, 0.8, (180, 180, 180), 2, cv2.LINE_AA)
    cv2.putText(frame, "Enter: Apply  |  Esc: Cancel", (20, 65),
                cv2.FONT_HERSHEY_SIMPLEX, 0.7, (140, 140, 140), 1, cv2.LINE_AA)

    return frame


def _draw_alignment_cross(frame, room_pt, H, w, h):
    ap = transform_point(room_pt, H)
    ax, ay = int(ap[0]), int(ap[1])
    if not (-50 <= ax < w + 50 and -50 <= ay < h + 50):
        return
    rx, ry = room_pt[0], room_pt[1]
    s = 20  # room空間でのサイズ
    color = (0, 255, 255)
    # 十字線をroom空間で定義して変換
    left = _to_int_point(transform_point((rx - s, ry), H))
    right = _to_int_point(transform_point((rx + s, ry), H))
    top = _to_int_point(transform_point((rx, ry - s), H))
    bot = _to_int_point(transform_point((rx, ry + s), H))
    cv2.line(frame, left, right, color, 3, cv2.LINE_AA)
    cv2.line(frame, top, bot, color, 3, cv2.LINE_AA)
    # 円をroom空間のポリゴンとして変換
    for r_size, thickness in [(5, 2), (s, 1)]:
        n_seg = 36
        pts = []
        for i in range(n_seg):
            angle = 2 * math.pi * i / n_seg
            tp = transform_point((rx + r_size * math.cos(angle),
                                  ry + r_size * math.sin(angle)), H)
            pts.append([int(tp[0]), int(tp[1])])
        cv2.polylines(frame, [np.array(pts)], True, color, thickness, cv2.LINE_AA)


def _draw_grid(frame, room_data, H, w, h):
    boundary = room_data['boundary']
    if not boundary:
        return

    tile_size = room_data.get('tile_size', 0)

    clip_rect = (0, 0, w, h)

    # プロジェクタの4隅を逆変換して、見えるroom空間の範囲を求める
    bxs = [p[0] for p in boundary]
    bys = [p[1] for p in boundary]
    min_x, max_x = min(bxs), max(bxs)
    min_y, max_y = min(bys), max(bys)
    try:
        H_inv = np.linalg.inv(H)
        for cx, cy in [(0, 0), (w, 0), (w, h), (0, h)]:
            rp = transform_point((cx, cy), H_inv)
            min_x = min(min_x, rp[0])
            max_x = max(max_x, rp[0])
            min_y = min(min_y, rp[1])
            max_y = max(max_y, rp[1])
    except np.linalg.LinAlgError:
        pass

    range_size = max(max_x - min_x, max_y - min_y)
    if tile_size > 0:
        # tile_sizeベースのグリッド（物理タイルと一致）
        spacing = tile_size
        # 多すぎる場合はtile_sizeの倍数で間引く
        while range_size / spacing > 150:
            spacing += tile_size
    else:
        # tile_size未設定時のフォールバック
        spacing = 50
        while range_size / spacing < 5 and spacing > 1:
            spacing = spacing // 2
        while range_size / spacing > 150:
            spacing *= 2

    min_x -= spacing
    max_x += spacing
    min_y -= spacing
    max_y += spacing

    def _hue_color(index):
        """インデックスに応じてHSV色相を回して RGB の色を返す。
        隣接線の色差を最大化するため golden angle (~137.5°相当) で回す。"""
        hue = int(index * 67) % 180  # 67 ≈ 180*0.372 (golden ratio complement)
        hsv = np.uint8([[[hue, 220, 230]]])
        rgb = cv2.cvtColor(hsv, cv2.COLOR_HSV2RGB)[0][0]
        return (int(rgb[0]), int(rgb[1]), int(rgb[2]))

    x = math.floor(min_x / spacing) * spacing
    ix = 0
    while x <= max_x:
        c = _hue_color(round(x / spacing))
        p1 = _to_clamped_int_point(transform_point((x, min_y), H))
        p2 = _to_clamped_int_point(transform_point((x, max_y), H))
        ret, c1, c2 = cv2.clipLine(clip_rect, p1, p2)
        if ret:
            cv2.line(frame, c1, c2, c, 2, cv2.LINE_AA)
        x += spacing
        ix += 1

    y = math.floor(min_y / spacing) * spacing
    iy = 0
    while y <= max_y:
        c = _hue_color(round(y / spacing))
        p1 = _to_clamped_int_point(transform_point((min_x, y), H))
        p2 = _to_clamped_int_point(transform_point((max_x, y), H))
        ret, c1, c2 = cv2.clipLine(clip_rect, p1, p2)
        if ret:
            cv2.line(frame, c1, c2, c, 2, cv2.LINE_AA)
        y += spacing
        iy += 1


def _build_soft_alpha(room_data, H, w, h, blur_size):
    """room 空間で全プロジェクタ quad の union からの内側距離を計算し、blur_size 幅で
    0→1 に立ち上がるアルファマップをスクリーン空間にワープして返す (float32, [0,1])。

    union のラスター化には全 quad をひとつのマスクに fillPoly するだけで済むので、
    重なりや共有辺は自動的に内部となり、プロジェクタ間シームはフェードしない。
    外周 (どの quad にも属さない側と接する辺) だけがボケる。
    """
    quads = [p.get('quad', []) for p in room_data.get('projectors', [])]
    quads = [q for q in quads if len(q) >= 3]
    if not quads:
        return None

    all_pts = [pt for q in quads for pt in q]
    xs = [p[0] for p in all_pts]
    ys = [p[1] for p in all_pts]
    pad = int(max(2, blur_size + 2))
    min_x = int(math.floor(min(xs))) - pad
    min_y = int(math.floor(min(ys))) - pad
    max_x = int(math.ceil(max(xs))) + pad
    max_y = int(math.ceil(max(ys))) + pad
    rw, rh = max_x - min_x, max_y - min_y
    if rw < 2 or rh < 2:
        return None

    room_mask = np.zeros((rh, rw), dtype=np.uint8)
    polys = [np.int32([[int(p[0]) - min_x, int(p[1]) - min_y] for p in q]) for q in quads]
    cv2.fillPoly(room_mask, polys, 255)
    for obs in room_data.get('obstacles', []):
        op = np.int32([[int(p[0]) - min_x, int(p[1]) - min_y] for p in obs['polygon']])
        if len(op) >= 3:
            cv2.fillPoly(room_mask, [op], 0)

    if blur_size <= 0.5:
        alpha_room = (room_mask.astype(np.float32) / 255.0)
    else:
        dist = cv2.distanceTransform(room_mask, cv2.DIST_L2, 5)
        t = np.clip(dist / blur_size, 0.0, 1.0)
        alpha_room = t * t * (3.0 - 2.0 * t)  # smoothstep

    # room_mask は原点を (min_x, min_y) シフトしているので、
    # スクリーン変換は H @ T (T は逆シフト) となる。
    T = np.array([[1.0, 0.0, float(min_x)],
                  [0.0, 1.0, float(min_y)],
                  [0.0, 0.0, 1.0]], dtype=np.float64)
    H_shifted = H @ T
    alpha_screen = cv2.warpPerspective(
        alpha_room, H_shifted, (w, h), flags=cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_CONSTANT, borderValue=0.0)
    return np.clip(alpha_screen, 0.0, 1.0)


def _build_mask(room_data, H, w, h):
    mask = np.zeros((h, w), dtype=np.uint8)
    boundary = room_data['boundary']
    if len(boundary) < 3:
        return mask

    # quad が boundary の内側にある場合、boundary を射影変換すると
    # 頂点が消失線の向こう側(w<0)に来て座標が反転し fillPoly が壊れる。
    # スクリーンの4隅を逆変換して boundary 内か判定し、全内なら全白にする。
    try:
        H_inv = np.linalg.inv(H)
        all_inside = all(
            point_in_polygon(transform_point(sc, H_inv), boundary)
            for sc in [(0, 0), (w - 1, 0), (w - 1, h - 1), (0, h - 1)]
        )
    except np.linalg.LinAlgError:
        all_inside = False

    if all_inside:
        mask[:] = 255
    else:
        bp = transform_points(boundary, H)
        if len(bp) >= 3:
            pts = _to_clamped_polygon(bp)
            cv2.fillPoly(mask, [pts], 255)

    for obs in room_data.get('obstacles', []):
        op = transform_points(obs['polygon'], H)
        if len(op) >= 3:
            pts = _to_clamped_polygon(op)
            cv2.fillPoly(mask, [pts], 0)
    return mask


def render_capture_frame(room_data, captured_image, projection_quad, render_size):
    """キャプチャした画像をプロジェクタ出力にワープ (RGB)"""
    w, h = render_size
    if len(projection_quad) != 4 or captured_image is None:
        return np.zeros((h, w, 3), dtype=np.uint8)

    if _quad_area(projection_quad) < 1e-6:
        frame = np.zeros((h, w, 3), dtype=np.uint8)
        _draw_warning(frame, "Quad too small", w, h)
        return frame

    try:
        H = compute_homography(projection_quad, render_size)
    except cv2.error:
        frame = np.zeros((h, w, 3), dtype=np.uint8)
        _draw_warning(frame, "Invalid quad shape", w, h)
        return frame

    boundary = room_data['boundary']
    xs = [p[0] for p in boundary]
    ys = [p[1] for p in boundary]
    min_x, min_y = min(xs), min(ys)
    max_x, max_y = max(xs), max(ys)
    room_w = max_x - min_x
    room_h = max_y - min_y
    if room_w < 1e-6 or room_h < 1e-6:
        return np.zeros((h, w, 3), dtype=np.uint8)

    src_h, src_w = captured_image.shape[:2]
    src_aspect = src_w / src_h
    room_aspect = room_w / room_h

    # cover: アスペクト比を保ちつつbounding box全体を覆う
    if src_aspect > room_aspect:
        # キャプチャが横長 → 高さを合わせ、左右をはみ出させる
        mapped_h = room_h
        mapped_w = room_h * src_aspect
    else:
        # キャプチャが縦長 → 幅を合わせ、上下をはみ出させる
        mapped_w = room_w
        mapped_h = room_w / src_aspect

    try:
        scale = float(room_data.get('capture_scale', 1.0) or 1.0)
    except (TypeError, ValueError):
        scale = 1.0
    scale = max(0.01, scale)
    mapped_w *= scale
    mapped_h *= scale

    cx = (min_x + max_x) / 2
    cy = (min_y + max_y) / 2

    src_corners = np.float32([[0, 0], [src_w, 0], [src_w, src_h], [0, src_h]])
    room_corners = np.float32([
        [cx - mapped_w / 2, cy - mapped_h / 2],
        [cx + mapped_w / 2, cy - mapped_h / 2],
        [cx + mapped_w / 2, cy + mapped_h / 2],
        [cx - mapped_w / 2, cy + mapped_h / 2],
    ])

    H_src_to_room = cv2.getPerspectiveTransform(src_corners, room_corners)
    M = H @ H_src_to_room

    frame = cv2.warpPerspective(captured_image, M, (w, h))

    frame, mask_any = _apply_boundary_mask(frame, room_data, H, w, h)

    if not mask_any:
        _draw_warning(frame, "Boundary outside projection area", w, h)

    return frame


def _to_int_point(pt):
    return (int(pt[0]), int(pt[1]))


def _to_clamped_int_point(pt, limit=500000):
    x = max(-limit, min(limit, int(pt[0])))
    y = max(-limit, min(limit, int(pt[1])))
    return (x, y)


def _to_clamped_polygon(points, limit=30000):
    """fillPoly/polylines 用に座標をクランプした int32 配列を返す"""
    return np.int32([[max(-limit, min(limit, int(p[0]))),
                      max(-limit, min(limit, int(p[1])))] for p in points])


def _quad_area(quad):
    """Shoelace formula で四角形の面積を計算"""
    n = len(quad)
    area = 0
    for i in range(n):
        j = (i + 1) % n
        area += quad[i][0] * quad[j][1]
        area -= quad[j][0] * quad[i][1]
    return abs(area) / 2


def _draw_warning(frame, text, w, h):
    """フレーム中央に警告テキストを描画"""
    font = cv2.FONT_HERSHEY_SIMPLEX
    scale = 0.7
    thickness = 2
    (tw, th), _ = cv2.getTextSize(text, font, scale, thickness)
    x = (w - tw) // 2
    y = (h + th) // 2
    cv2.putText(frame, text, (x, y), font, scale, (180, 180, 180), thickness, cv2.LINE_AA)
