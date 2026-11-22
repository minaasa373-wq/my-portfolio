#!/usr/bin/env bash
# 三面図 (sheet.png) → ボクセル → スライス・アトラス (../atlas.webp, ../meta.js) を再生成する
# 必要: python3, numpy, scipy, pillow
set -euo pipefail
cd "$(dirname "$0")"
python3 crop.py    # 4ビューを切り出し、背景を除去 → v_*.png
python3 build.py   # ビジュアルハルでボクセル化 → occ.npy
python3 color.py   # 法線・遮蔽を考慮した4方向テクスチャ投影 → rgba.npy
python3 pack.py    # スライスを切り詰めてアトラスに詰める → atlas.webp, meta.json
cp atlas.webp ../atlas.webp
python3 -c "import json;m=json.load(open('meta.json'));open('../meta.js','w').write('window.STACK_META='+json.dumps(m,separators=(',',':'))+';\n')"
echo "done: ../atlas.webp ../meta.js"
