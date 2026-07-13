# ashiato2

床面プロジェクション向けのキャリブレーション／アライメントツール。プロジェクタから床に投影する映像（足跡などのインタラクティブコンテンツ）を、部屋の形・障害物・複数プロジェクタの位置に合わせて **台形補正 + プロジェクタ間アライメント** するための Python 製 GUI エディタです。

このリポジトリ自体はキャリブレータであり、実際の足跡などのコンテンツ描画は外部レンダラ（p5.js 等）に委譲します。エディタでの調整結果は `projection_config.json` にエクスポートされ、外部レンダラから読み込んで利用します。

---

## 主な機能

- **部屋境界（Room Boundary）の編集** — 任意多角形で部屋の形状を定義
- **障害物（Obstacles）の編集** — 机などをマスクして映像が乗らないようにする
- **プロジェクション Quad の編集** — プロジェクタの投影四角形（8DOF 台形補正）を床面に合わせる
- **複数プロジェクタ対応** — 同一の room 座標系上で複数台を統合管理
- **Floor Markers + 距離入力** — 床に置いた基準マーカーの実測距離からプロジェクタ位置を推定
- **プロジェクタ間アライメント** — 三角測量 / 相似変換で複数プロジェクタを整合させる（4DOF、`alignment.py`）
- **Alignment Markers** — 全プロジェクタに共通の目視合わせ点を表示
- **Live Mode（Window Capture）** — 外部アプリのウィンドウをキャプチャし、部屋境界に合わせて warp して投影
- **Edge Blur** — 部屋の外周だけをフェード（プロジェクタ間の継ぎ目はシャープに維持）
- **プレビュー／プロジェクション出力ウィンドウ** — グリッド・境界・障害物マスクをリアルタイム表示
- **プリセット保存・復元** — `presets/` 配下に JSON として設定を永続化
- **ホモグラフィ変換のエクスポート** — 外部レンダラ連携用の `projection_config.json` を書き出し

## 必要環境

- Python 3.9 以上
- Tkinter（macOS の Homebrew Python では `brew install python-tk` が別途必要な場合あり）
- 依存パッケージ:
  - `opencv-python >= 4.8`
  - `numpy >= 1.24`
  - `Pillow >= 10.0`
- 任意（macOS の高速ウィンドウキャプチャ用）:
  - `pyobjc-framework-Quartz`

## インストール

```bash
git clone git@github.com:ryuto1246/ashiato2.git
cd ashiato2
pip install -r requirements.txt
```

## 起動

```bash
python3 main.py
```

---

## 操作

### モード切替（キー `1` / `2` / `3`）

| キー | モード | 内容 |
|-----|--------|------|
| `1` | Room Boundary   | 部屋の外形を編集 |
| `2` | Obstacles       | 机などの障害物を編集 |
| `3` | Projection Quads | プロジェクタの投影範囲（4点）を編集 |

### キャンバス基本操作

- ノードをドラッグ: 形状を調整
- ダブルクリック: 辺の途中にノード追加
- 右クリック: ノード削除
- Shift + ドラッグ: 画面パン
- マウスホイール: ズーム
- `f`: 全体フィット
- `p`: 選択中プロジェクタの出力ウィンドウを開く
- `Esc`: 実行中の操作（キャリブレーション／ポジショニング等）をキャンセル

### サイドバー各パネル

| パネル | 用途 |
|--------|------|
| **Edit Mode** | 上記モードの切替 |
| **Obstacles** | 障害物の追加・削除 |
| **Floor Tiles & Calibration** | タイルサイズ設定と、選択プロジェクタの Calibrate（形状のみ調整）／Move・Rotate・Scale（位置微調整） |
| **Projectors** | プロジェクタ追加／削除、解像度指定、出力ウィンドウの開閉 |
| **Floor Markers** | 床マーカーの登録・観測（各プロジェクタから）・実測距離入力・`Align Projectors` 実行 |
| **Live Mode** | 外部ウィンドウをキャプチャして投影（境界基準スケール調整あり） |
| **Edge Blur** | 部屋外周のフェード ON/OFF・幅指定 |
| **Alignment Markers** | 目視合わせ用の共通点を追加 |
| **Presets** | プリセットの保存・読込／`projection_config.json` エクスポート |

### 実プロジェクタでのキャリブレーション手順（概要）

1. `Projection Quads` モードで各プロジェクタの Quad を大まかに配置し、床の実寸に合わせる
2. **Floor Markers** に基準マーカー（床に置いた目印）を登録し、各プロジェクタから `Observe Markers` で観測位置を記録
3. 共有マーカーが不足する場合は、マーカー間の実測距離（cm）を入力
4. `Align Projectors` を実行してプロジェクタ間を整合
5. 必要に応じて `Edge Blur` や `Alignment Markers` で継ぎ目・目視ズレを微調整
6. `Presets` から保存 → 外部レンダラ用に JSON エクスポート

より詳しい操作手順・テスト手順は [`TODO.txt`](./TODO.txt) を参照してください。

---

## 外部レンダラ連携（p5.js など）

エクスポートされる `projection_config.json` の構造と、p5.js から読み込んで足跡等を投影する実装例は [`INTEGRATION_GUIDE.md`](./INTEGRATION_GUIDE.md) を参照してください。

主な内容:

- JSON スキーマ（`room` / `projectors` / `homography`）
- room 座標系 → プロジェクタ画素座標へのホモグラフィ変換関数
- 部屋境界・障害物マスクの適用方法
- 複数プロジェクタでの整合的な描画

## プロジェクト構成

```
ashiato2/
├── main.py                 # エントリポイント
├── app.py                  # メインアプリ（Tkinter ルート／プロジェクタ管理／プリセット／エクスポート）
├── app_calibration.py      # キャリブレーション／ポジショニング／マーカー観測 Mixin
├── editor_canvas.py        # 編集キャンバス（ノード操作 / ズーム / パン）
├── sidebar.py              # 左サイドバー UI 構築
├── projection_window.py    # 投影出力ウィンドウ・プレビュー窓
├── renderer.py             # フレーム描画（グリッド / 境界 / マスク / キャプチャ warp）
├── geometry.py             # ホモグラフィ計算・点変換
├── alignment.py            # 三角測量 + 相似変換によるプロジェクタ間アライメント
├── window_capture.py       # 外部ウィンドウキャプチャ（Quartz / screencapture）
├── preset_manager.py       # プリセット I/O
├── presets/                # 保存済みプリセット
├── requirements.txt
├── INTEGRATION_GUIDE.md    # p5.js 連携ガイド
└── TODO.txt                # 詳細な操作手順・テスト手順
```

## 座標系について

- **room 座標系**: 部屋を表す任意単位の 2D 座標。`boundary` / `obstacles` / `quad` / `alignment_points` はすべてこの系。`tile_size`（既定 30）は「room 単位 / タイル1枚」を意味し、概ね cm 相当として扱えます。
- **プロジェクタ座標系**: 各プロジェクタの出力ピクセル座標（左上原点、右下 = `resolution`）。
- 両者は各プロジェクタごとの 3×3 ホモグラフィ行列で相互変換されます（`geometry.compute_homography`）。
- 台形補正（8DOF）とプロジェクタ間アライメント（4DOF: 平行移動 + 回転 + 一様スケール）は責務が分離されており、`alignment.py` は後者のみを扱います。
