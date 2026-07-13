# 足跡プロジェクション 統合ガイド（p5.js 向け）

このドキュメントは、ashiato2 キャリブレーションツールがエクスポートする `projection_config.json` を p5.js で読み込み、足跡をプロジェクタに正しく投影するための解説です。LLMに読み込ませてコード生成の参考にすることを想定しています。

---

## エクスポートされるJSON構造

```json
{
  "room": {
    "boundary": [[x,y], ...],
    "obstacles": [{"name": "desk", "polygon": [[x,y], ...]}, ...]
  },
  "projectors": [
    {
      "name": "Projector 1",
      "resolution": [1920, 1080],
      "quad": [[x1,y1], [x2,y2], [x3,y3], [x4,y4]],
      "homography": [[h00,h01,h02],[h10,h11,h12],[h20,h21,h22]],
      "homography_inverse": [[...], [...], [...]]
    }
  ],
  "tile_size": 30
}
```

## 座標系

- **room座標系**: 部屋を表す任意単位の2D座標。boundary, obstacles, quad はすべてこの座標系。tile_size=30 なら、30単位 = タイル1枚分（概ねcm相当）。
- **プロジェクタ座標系**: 各プロジェクタの出力ピクセル座標。左上が (0,0)、右下が (resolution[0], resolution[1])。

## quad の意味

`quad` はプロジェクタの投影領域を room 座標系で表した4点。順序は:

```
quad[0] = TL (プロジェクタ左上に対応する部屋座標)
quad[1] = TR (プロジェクタ右上)
quad[2] = BR (プロジェクタ右下)
quad[3] = BL (プロジェクタ左下)
```

## homography の意味

`homography` は 3x3 の射影変換行列で、**room座標 → プロジェクタピクセル座標** の変換を行います。

足跡の座標が room 座標系で `(rx, ry)` のとき:

```
[px]       [h00 h01 h02]   [rx]
[py] = H * [h10 h11 h12] * [ry]
[pw]       [h20 h21 h22]   [ 1]

プロジェクタX = px / pw
プロジェクタY = py / pw
```

`homography_inverse` はその逆変換（プロジェクタピクセル → room座標）。

## p5.js での使い方

### 1. JSONの読み込み

```javascript
let config;

function preload() {
  config = loadJSON('projection_config.json');
}
```

### 2. ホモグラフィ変換関数

```javascript
// room座標 → プロジェクタピクセル座標
function roomToProjector(rx, ry, H) {
  const w = H[2][0] * rx + H[2][1] * ry + H[2][2];
  const px = (H[0][0] * rx + H[0][1] * ry + H[0][2]) / w;
  const py = (H[1][0] * rx + H[1][1] * ry + H[1][2]) / w;
  return { x: px, y: py };
}
```

### 3. 足跡の描画

```javascript
function draw() {
  background(0);

  const proj = config.projectors[0]; // 使用するプロジェクタ
  const H = proj.homography;
  const resW = proj.resolution[0];
  const resH = proj.resolution[1];

  // キャンバスサイズとプロジェクタ解像度の比率
  const scaleX = width / resW;
  const scaleY = height / resH;

  // 部屋境界をマスクとして描画（クリッピング用）
  // ※ 足跡が部屋外に出ないように

  // 足跡を描画（footprintsは別途取得）
  for (const fp of footprints) {
    const pos = roomToProjector(fp.x, fp.y, H);
    const sx = pos.x * scaleX;
    const sy = pos.y * scaleY;

    // 向きもホモグラフィで変換（局所的な回転・スケールを推定）
    const tipRoom = {
      x: fp.x + Math.cos(fp.angle) * 10,
      y: fp.y + Math.sin(fp.angle) * 10
    };
    const tipProj = roomToProjector(tipRoom.x, tipRoom.y, H);
    const dx = tipProj.x * scaleX - sx;
    const dy = tipProj.y * scaleY - sy;
    const projAngle = Math.atan2(dy, dx);
    const localScale = Math.sqrt(dx * dx + dy * dy) / 10;

    push();
    translate(sx, sy);
    rotate(projAngle);
    scale(localScale);
    // 足跡の形状を描画（ここはお好みで）
    ellipse(0, 0, 26, 8); // 長さ26, 幅8 程度
    pop();
  }
}
```

### 4. 部屋境界・障害物のマスク

room座標のポリゴンを変換して描画すれば、投影範囲のクリッピングに使えます:

```javascript
function drawRoomMask(boundary, H, scaleX, scaleY) {
  beginShape();
  for (const pt of boundary) {
    const p = roomToProjector(pt[0], pt[1], H);
    vertex(p.x * scaleX, p.y * scaleY);
  }
  endShape(CLOSE);
}
```

### 5. 複数プロジェクタ対応

プロジェクタが複数ある場合、それぞれ別の p5 キャンバス（または別ウィンドウ）で描画し、各プロジェクタの `homography` を使って変換します。足跡データは共通、変換行列だけが異なります。

## 重要な注意点

- **ホモグラフィは直線を直線に変換する**ので、ポリゴンの辺は変換後も直線。頂点だけ変換すればOK。
- **曲線（円・楕円）は変換で歪む**。足跡を円で描く場合、room空間で円の頂点を多角形近似してから変換するか、上記のように局所スケール＋回転で近似するかの2択。局所近似で十分な場合がほとんど。
- **pw (= H[2][0]*rx + H[2][1]*ry + H[2][2]) が0に近い点**は投影面の裏側にあたるため描画しない。
- 足跡が `boundary` の外にある場合や `obstacles` の内部にある場合は描画をスキップすべき。
