import numpy as np
import cv2


def compute_homography(quad_room, projector_size):
    """Room空間の4点 → プロジェクタピクセル矩形へのホモグラフィを計算"""
    w, h = projector_size
    src = np.float32(quad_room).reshape(4, 2)
    dst = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
    return cv2.getPerspectiveTransform(src, dst)


def transform_point(point, H):
    """ホモグラフィで1点を変換"""
    p = np.float64([point[0], point[1], 1.0])
    tp = H @ p
    if abs(tp[2]) < 1e-10:
        return (0.0, 0.0)
    return (tp[0] / tp[2], tp[1] / tp[2])


def transform_points(points, H):
    """ホモグラフィで複数点を変換"""
    if not points:
        return []
    pts = np.float64([[p[0], p[1]] for p in points]).reshape(-1, 1, 2)
    transformed = cv2.perspectiveTransform(pts, H)
    return [(float(p[0]), float(p[1])) for p in transformed.reshape(-1, 2)]


def point_in_polygon(point, polygon):
    """Ray castingによる点のポリゴン内判定"""
    x, y = point
    n = len(polygon)
    inside = False
    j = n - 1
    for i in range(n):
        xi, yi = polygon[i][0], polygon[i][1]
        xj, yj = polygon[j][0], polygon[j][1]
        if ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / (yj - yi) + xi):
            inside = not inside
        j = i
    return inside
