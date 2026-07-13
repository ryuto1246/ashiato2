"""プロジェクタ間アライメント: 三角測量・相似変換"""
import math
import numpy as np

from geometry import compute_homography, transform_point


def _triangulate_both(p1, d1, p2, d2):
    """2円の2交点を計算。返値: (s1, s2) or None"""
    ax, ay = p1[0], p1[1]
    bx, by = p2[0], p2[1]
    dx = bx - ax
    dy = by - ay
    d = math.hypot(dx, dy)

    if d < 1e-10 or d > d1 + d2 + 1e-6 or d < abs(d1 - d2) - 1e-6:
        return None

    a = (d1 * d1 - d2 * d2 + d * d) / (2 * d)
    h_sq = d1 * d1 - a * a
    if h_sq < 0:
        h_sq = 0.0
    h = math.sqrt(h_sq)

    mx = ax + a * dx / d
    my = ay + a * dy / d

    s1 = (mx + h * dy / d, my - h * dx / d)
    s2 = (mx - h * dy / d, my + h * dx / d)

    return (s1, s2)


def trilaterate_from_known(num_markers, known_positions, distances, hint_positions=None):
    """既知のマーカー位置から距離制約で残りのマーカーを三角測量する。

    Args:
        num_markers: マーカー総数
        known_positions: {marker_index: [x, y], ...} 既知マーカーの位置
        distances: [(i, j, distance), ...] のリスト
        hint_positions: {marker_index: [x, y], ...} 三角測量の曖昧性解消用ヒント位置

    Returns:
        [[x, y] or None, ...] のリスト
    """
    dist_map = {}
    for i, j, d in distances:
        dist_map[(min(i, j), max(i, j))] = d

    positions = [None] * num_markers
    placed = set()
    for mi, pos in known_positions.items():
        positions[mi] = list(pos)
        placed.add(mi)

    remaining = set(range(num_markers)) - placed
    for _ in range(num_markers * num_markers):
        if not remaining:
            break
        found = False
        for k in sorted(remaining):
            refs = []
            for p in sorted(placed):
                key = (min(p, k), max(p, k))
                if key in dist_map:
                    refs.append((p, dist_map[key]))
                if len(refs) >= 2:
                    break
            if len(refs) >= 2:
                candidates = _triangulate_both(
                    positions[refs[0][0]], refs[0][1],
                    positions[refs[1][0]], refs[1][1])
                if candidates is not None:
                    s1, s2 = candidates
                    if hint_positions and k in hint_positions:
                        hint = hint_positions[k]
                        d1 = (s1[0] - hint[0]) ** 2 + (s1[1] - hint[1]) ** 2
                        d2 = (s2[0] - hint[0]) ** 2 + (s2[1] - hint[1]) ** 2
                        pos = s1 if d1 <= d2 else s2
                    else:
                        pos = s1 if s1[1] >= s2[1] else s2
                    positions[k] = list(pos)
                    placed.add(k)
                    remaining.discard(k)
                    found = True
                    break
        if not found:
            break

    return positions


def compute_similarity(correspondences):
    """点対応から相似変換パラメータを計算する。

    correspondences: [(src, dst), ...]
    変換: x' = a*x - b*y + tx,  y' = b*x + a*y + ty

    Returns: (a, b, tx, ty) or None
    """
    n = len(correspondences)
    if n < 2:
        return None

    A = np.zeros((2 * n, 4))
    rhs = np.zeros(2 * n)

    for i, (src, dst) in enumerate(correspondences):
        x, y = src
        u, v = dst
        A[2 * i] = [x, -y, 1, 0]
        A[2 * i + 1] = [y, x, 0, 1]
        rhs[2 * i] = u
        rhs[2 * i + 1] = v

    result, _, _, _ = np.linalg.lstsq(A, rhs, rcond=None)
    return tuple(result)


def apply_similarity(points, a, b, tx, ty):
    """相似変換を点リストに適用"""
    return [[a * p[0] - b * p[1] + tx,
             b * p[0] + a * p[1] + ty] for p in points]


def align_projectors(room_data, flip=False):
    """マーカー観測でプロジェクタ間の位置を合わせる（純粋な計算ロジック）。

    Returns: dict with keys:
        aligned: int - 調整済みプロジェクタ数
        total: int - 調整対象プロジェクタ数
        ref_idx: int - 参照プロジェクタインデックス
        unplaced: set - 位置不明マーカーのインデックス集合
        errors: list[str]
        suggestions: list[str]
    Raises: ValueError for validation errors
    """
    markers = room_data.get('floor_markers', [])
    projectors = room_data.get('projectors', [])
    dists = room_data.get('marker_distances', [])

    if len(markers) < 1:
        raise ValueError("マーカーが必要です")

    ref_idx, ref_known = _select_reference_projector(projectors, markers, dists)
    if ref_idx is None:
        raise ValueError("2個以上のマーカーを観測したプロジェクタが必要です")

    hint_positions = _compute_hint_positions(projectors, markers, ref_known)
    marker_positions = _resolve_marker_positions(markers, ref_known, dists, hint_positions)

    placed = {i for i, p in enumerate(marker_positions) if p is not None}
    unplaced = set(range(len(markers))) - placed

    dist_map = {}
    for i, j, d in dists:
        dist_map[(min(i, j), max(i, j))] = d

    obs_projs = [(i, proj) for i, proj in enumerate(projectors)
                 if len(proj.get('marker_obs', {})) >= 1]

    aligned, errors, suggestions = _align_each_projector(
        obs_projs, ref_idx, projectors, markers, marker_positions,
        placed, dist_map, flip)

    # 不足情報のサジェスト
    if aligned < len(obs_projs):
        for pi, proj in obs_projs:
            if pi == ref_idx:
                continue
            obs_mi = {int(k) for k in proj.get('marker_obs', {})}
            if len(obs_mi & placed) >= 1:
                continue
            obs_str = ", ".join(f"M{m+1}" for m in sorted(obs_mi))
            placed_str = ", ".join(f"M{m+1}" for m in sorted(placed))
            suggestions.append(
                f"P{pi+1}: 共有マーカーなし → 共有マーカーを1個観測するか、"
                f"参照側({placed_str})とP{pi+1}側({obs_str})間の距離を2つ入力してください")

    return {
        'aligned': aligned,
        'total': len(obs_projs),
        'ref_idx': ref_idx,
        'unplaced': unplaced,
        'errors': errors,
        'suggestions': suggestions,
    }


def _select_reference_projector(projectors, markers, dists):
    """最も多くのマーカーを解決できる参照プロジェクタを選択する。

    Returns: (ref_idx, known_positions) or (None, None)
    """
    ref_candidates = [(i, proj) for i, proj in enumerate(projectors)
                      if len(proj.get('marker_obs', {})) >= 2]
    if not ref_candidates:
        return None, None

    best_ref_idx = None
    best_known = None
    best_count = -1

    for pi_cand, proj_cand in ref_candidates:
        obs_cand = proj_cand['marker_obs']
        pw_c, ph_c = proj_cand.get('resolution', [1920, 1080])
        try:
            H_c = compute_homography(proj_cand['quad'], (pw_c, ph_c))
            H_c_inv = np.linalg.inv(H_c)
        except Exception:
            continue
        known_c = {}
        for mi_key, (nx, ny) in obs_cand.items():
            mi = int(mi_key)
            if mi < len(markers):
                sp = transform_point((nx * pw_c, ny * ph_c), H_c_inv)
                known_c[mi] = [sp[0], sp[1]]
        if dists:
            pos_c = trilaterate_from_known(len(markers), known_c, dists)
            count = sum(1 for p in pos_c if p is not None)
        else:
            count = len(known_c)
        if count > best_count:
            best_count = count
            best_ref_idx = pi_cand
            best_known = known_c

    return best_ref_idx, best_known


def _compute_hint_positions(projectors, markers, ref_known):
    """三角測量の曖昧性解消用ヒント位置を計算する。"""
    hint_positions = {}
    for pi2, proj2 in enumerate(projectors):
        obs2 = proj2.get('marker_obs', {})
        if not obs2:
            continue
        pw2, ph2 = proj2.get('resolution', [1920, 1080])
        try:
            H2 = compute_homography(proj2['quad'], (pw2, ph2))
            H2_inv = np.linalg.inv(H2)
        except Exception:
            continue
        obs2_room = {}
        for mi_key, (nx, ny) in obs2.items():
            mi = int(mi_key)
            obs2_room[mi] = transform_point((nx * pw2, ny * ph2), H2_inv)
        for mi in obs2_room:
            if mi in ref_known or mi in hint_positions or mi >= len(markers):
                continue
            for anchor in ref_known:
                if anchor in obs2_room:
                    dx = obs2_room[mi][0] - obs2_room[anchor][0]
                    dy = obs2_room[mi][1] - obs2_room[anchor][1]
                    hint_positions[mi] = [
                        ref_known[anchor][0] + dx,
                        ref_known[anchor][1] + dy
                    ]
                    break
    return hint_positions


def _resolve_marker_positions(markers, ref_known, dists, hint_positions):
    """直接観測 + 三角測量でマーカー位置を確定する。"""
    if dists:
        return trilaterate_from_known(len(markers), ref_known, dists, hint_positions)
    positions = [None] * len(markers)
    for mi, pos in ref_known.items():
        positions[mi] = pos
    return positions


def _align_each_projector(obs_projs, ref_idx, projectors, markers,
                          marker_positions, placed, dist_map, flip):
    """各非参照プロジェクタを調整する。

    Returns: (aligned_count, errors, suggestions)
    """
    aligned = 0
    errors = []
    suggestions = []

    for pi, proj in obs_projs:
        if pi == ref_idx:
            aligned += 1
            continue

        obs = proj.get('marker_obs', {})
        if not obs:
            continue
        pw2, ph2 = proj.get('resolution', [1920, 1080])

        try:
            H = compute_homography(proj['quad'], (pw2, ph2))
            H_inv = np.linalg.inv(H)
        except Exception as e:
            errors.append(f"P{pi+1}: homography error: {e}")
            continue

        correspondences = []
        for mi_key, (nx, ny) in obs.items():
            mi = int(mi_key)
            if mi < len(marker_positions) and marker_positions[mi] is not None:
                screen_pt = (nx * pw2, ny * ph2)
                room_pt = transform_point(screen_pt, H_inv)
                target_pt = marker_positions[mi]
                correspondences.append((list(room_pt), target_pt, mi))

        if len(correspondences) >= 2:
            pairs = [(src, dst) for src, dst, _ in correspondences]
            result = compute_similarity(pairs)
            if result is None:
                errors.append(f"P{pi+1}: 相似変換の計算に失敗")
                continue
            a, b, tx, ty = result
            scale = math.sqrt(a * a + b * b)
            if scale < 1e-10:
                errors.append(f"P{pi+1}: 相似変換のスケールが0に近い")
                continue
            if abs(scale - 1.0) > 0.01:
                print(f"[Align] P{pi+1}: scale={scale:.4f} (expected ~1.0), "
                      f"normalizing to rigid transform")
            # スケールを除去して回転+平行移動のみ適用
            a_r = a / scale
            b_r = b / scale
            # 正規化した回転で tx, ty を再計算
            tx_r = 0.0
            ty_r = 0.0
            for src, dst in pairs:
                tx_r += dst[0] - (a_r * src[0] - b_r * src[1])
                ty_r += dst[1] - (b_r * src[0] + a_r * src[1])
            tx_r /= len(pairs)
            ty_r /= len(pairs)
            proj['quad'] = apply_similarity(proj['quad'], a_r, b_r, tx_r, ty_r)
            aligned += 1

        elif len(correspondences) == 1:
            src_pt, dst_pt, _ = correspondences[0]
            tx = dst_pt[0] - src_pt[0]
            ty = dst_pt[1] - src_pt[1]
            proj['quad'] = apply_similarity(proj['quad'], 1.0, 0.0, tx, ty)
            aligned += 1

        else:
            ok = _align_by_cross_distances(
                pi, proj, obs, markers, marker_positions,
                placed, dist_map, flip, pw2, ph2, errors)
            if ok:
                aligned += 1

    return aligned, errors, suggestions


def _align_by_cross_distances(pi, proj, obs, markers, marker_positions,
                              placed, dist_map, flip, pw, ph, errors):
    """0共有マーカー時: クロス距離で2円交差から平行移動を計算。

    既知マーカー位置(参照側)とP2のローカルマーカー位置の差ベクトル u に対して
    |t - u| = d (距離制約) を2つ立て、_triangulate_both で2解を得る。

    Returns: True if alignment succeeded
    """
    try:
        H = compute_homography(proj['quad'], (pw, ph))
        H_inv = np.linalg.inv(H)
    except Exception:
        return False

    p2_markers = {}
    for mi_key, (nx, ny) in obs.items():
        mi = int(mi_key)
        if mi < len(markers):
            sp = transform_point((nx * pw, ny * ph), H_inv)
            p2_markers[mi] = [sp[0], sp[1]]

    cross_pairs = []
    for (mi, mj), d in dist_map.items():
        if mi in placed and mj in p2_markers and mi not in p2_markers:
            u = [marker_positions[mi][0] - p2_markers[mj][0],
                 marker_positions[mi][1] - p2_markers[mj][1]]
            cross_pairs.append((u, d))
        elif mj in placed and mi in p2_markers and mj not in p2_markers:
            u = [marker_positions[mj][0] - p2_markers[mi][0],
                 marker_positions[mj][1] - p2_markers[mi][1]]
            cross_pairs.append((u, d))
        if len(cross_pairs) >= 2:
            break

    if len(cross_pairs) >= 2:
        u1, d1 = cross_pairs[0]
        u2, d2 = cross_pairs[1]
        center_dist = math.hypot(u1[0] - u2[0], u1[1] - u2[1])
        print(f"[Align] P{pi+1} cross-distance: "
              f"center_dist={center_dist:.1f} room units, "
              f"d1={d1:.1f}cm, d2={d2:.1f}cm, "
              f"range=[{abs(d1-d2):.1f}, {d1+d2:.1f}]")
        # 2円交差: |t - u1| = d1, |t - u2| = d2
        result = _triangulate_both(u1, d1, u2, d2)
        if result is not None:
            t1, t2 = result
            tx, ty = t1 if flip else t2
            proj['quad'] = apply_similarity(proj['quad'], 1.0, 0.0, tx, ty)
            return True
        else:
            msg = (f"P{pi+1}: 2円が交差しません "
                   f"(中心間距離={center_dist:.1f}, 必要範囲={abs(d1-d2):.1f}〜{d1+d2:.1f})")
            if center_dist > d1 + d2:
                ratio = center_dist / (d1 + d2)
                msg += f"\n  → 中心間距離が大きすぎます(×{ratio:.2f})。"
                msg += "距離値が小さいか、キャリブレーション後のスケールが合っていません"
            elif center_dist < abs(d1 - d2):
                msg += "\n  → 中心間距離が小さすぎます。距離値を確認してください"
            errors.append(msg)
    else:
        obs_str = ", ".join(f"M{int(k)+1}" for k in obs)
        placed_str = ", ".join(f"M{m+1}" for m in sorted(placed))
        errors.append(
            f"P{pi+1}: 共有マーカーなし。参照側({placed_str})とP{pi+1}側({obs_str})間の"
            f"距離が2つ必要です（現在{len(cross_pairs)}個）")
    return False
