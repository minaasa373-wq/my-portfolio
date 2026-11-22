#!/usr/bin/env bash
# 羊ヶ丘展望台ボクセルジオラマを生成し ../atlas_*.webp と ../meta.js を書き出す（python3 + numpy + scipy + pillow）
set -euo pipefail
cd "$(dirname "$0")"
for v in summer winter; do python3 gen.py $v; python3 light.py $v; python3 pack.py $v; cp atlas_$v.webp ../; done
python3 -c "
import json
m={v:json.load(open(f'meta_{v}.json')) for v in ('summer','winter')}
open('../meta.js','w').write('window.SCENE_META='+json.dumps(m,separators=(',',':'))+';\n')"
echo done
