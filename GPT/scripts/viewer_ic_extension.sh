#!/usr/bin/env bash
################################################################################
# universe_simulator 확장: T9 자체 생성 초기조건(IC) 3D 뷰어
#
# 기존 Flask 앱(app.py)에 /ic 페이지와 /api/ic/* 라우트를 추가한다.
# 기존 라우트·템플릿·충돌 애니메이션은 건드리지 않는다.
# 원본 HDF5는 읽기 전용으로만 연다.
#
# 실행: bash viewer_ic_extension.sh
# 되돌리기: cp app.py.bak_ICVIEWER_<시각> app.py
#
# 작성: Manus, 2026-12-01
################################################################################
set -u

VIEWER_DIR="/home/soulm/SWIFT/universe_simulator"
APP="$VIEWER_DIR/app.py"
VENV="/home/soulm/SWIFT/examples/Planetary/DemoImpact/.venv"
PY="$VENV/bin/python"
IC_DIR="/home/soulm/SWIFT-settling-build/examples/Planetary/IC_run_20261201a"
MARKER="# === IC VIEWER EXTENSION (Manus 2026-12-01) ==="
STAMP=$(date +%Y%m%d_%H%M%S)

if [ ! -f "$APP" ]; then echo "FAIL: app.py 없음: $APP"; exit 2; fi
if grep -q "$MARKER" "$APP"; then echo "INFO: 이미 확장 적용됨. 변경 없음."; exit 0; fi
if [ ! -x "$PY" ]; then echo "FAIL: venv python 없음"; exit 2; fi
if ! grep -qE "^app *= *Flask\(" "$APP"; then
    echo "FAIL: app.py에서 'app = Flask(__name__)' 패턴을 찾지 못했습니다. 구조 확인이 필요합니다."
    exit 2
fi

BAK="$APP.bak_ICVIEWER_$STAMP"
cp -n "$APP" "$BAK" || { echo "FAIL: 백업 실패"; exit 2; }
echo "백업: $BAK"

"$PY" - "$APP" "$BAK" "$IC_DIR" "$MARKER" <<'PYEOF'
import sys

app_path, bak, ic_dir, marker = sys.argv[1:5]
src = open(app_path, encoding="utf-8").read()

block = marker + r'''
import json as _ic_json
from flask import Response as _IcResponse, jsonify as _ic_jsonify

IC_DIR = %r
IC_BODIES = {
    "target": {"file": "demo_target_n50.hdf5", "label": "원시지구 (proto-Earth)",
               "mass_e": 0.887, "note": "WoMa/SEAGen 자체 생성 초기 조건"},
    "impactor": {"file": "demo_impactor_n50.hdf5", "label": "테이아 (Theia)",
                 "mass_e": 0.133, "note": "WoMa/SEAGen 자체 생성 초기 조건"},
}


def _ic_load(body):
    import h5py
    import numpy as np
    meta = IC_BODIES[body]
    path = IC_DIR + "/" + meta["file"]
    with h5py.File(path, "r") as f:
        p = f["PartType0"]
        x = p["Coordinates"][:].astype("float32")
        m = p["Masses"][:]
        ids = p["MaterialIDs"][:].astype("int32") if "MaterialIDs" in p else np.zeros(len(m), "int32")
    return x, m, ids


@app.route("/api/ic/list")
def ic_list():
    import os
    out = {}
    for k, v in IC_BODIES.items():
        path = IC_DIR + "/" + v["file"]
        out[k] = dict(v, exists=os.path.isfile(path), path=path)
    return _ic_jsonify(out)


@app.route("/api/ic/particles/<body>")
def ic_particles(body):
    if body not in IC_BODIES:
        return _ic_jsonify({"error": "unknown body"}), 404
    x, m, ids = _ic_load(body)
    u, c = __import__("numpy").unique(ids, return_counts=True)
    meta = dict(IC_BODIES[body])
    meta.update(dict(n=int(len(m)), mass=float(m.sum()),
                     materials={int(a): int(b) for a, b in zip(u, c)},
                     state="initial_condition"))
    return _ic_jsonify({"meta": meta, "positions": x.reshape(-1).tolist(),
                        "ids": ids.tolist()})


@app.route("/ic")
def ic_viewer():
    return _IcResponse(IC_HTML, mimetype="text/html")


IC_HTML = r"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8">
<title>SWIFT IC Viewer — proto-Earth / Theia</title>
<style>
 body{margin:0;background:#05070d;color:#dfe6f2;font-family:system-ui,sans-serif;overflow:hidden}
 #ui{position:fixed;top:10px;left:10px;z-index:5;background:rgba(10,14,24,.85);padding:12px 14px;border-radius:10px;font-size:13px;line-height:1.55}
 #ui button{margin-right:6px;padding:6px 10px;border:1px solid #3b4a66;background:#131a2a;color:#dfe6f2;border-radius:6px;cursor:pointer}
 #ui button.on{background:#2b6cb0;border-color:#63b3ed}
 #badge{display:inline-block;margin-left:6px;padding:2px 8px;border-radius:10px;background:#7b341e;color:#fbd38d;font-size:11px}
 #hud{position:fixed;bottom:10px;left:10px;z-index:5;background:rgba(10,14,24,.85);padding:10px 14px;border-radius:10px;font-size:13px}
 #hud b{color:#90cdf4}
 label{display:block;margin-top:6px}
 input[type=range]{width:180px;vertical-align:middle}
</style></head><body>
<div id="ui">
 <div><b>SWIFT 초기 조건 뷰어</b><span id="badge">정착 전 초기 조건</span></div>
 <div style="margin-top:8px">
  <button id="b_target" class="on">원시지구</button><button id="b_impactor">테이아</button>
  <button id="b_rot" class="on">자동 회전</button>
 </div>
 <label>단면 위치 <input id="clip" type="range" min="-8" max="8" step="0.1" value="8"> <span id="clipv">전체</span></label>
 <div style="margin-top:6px;color:#9fb3c8">드래그 회전 · 휠 확대/축소</div>
</div>
<div id="hud">불러오는 중…</div>
<script type="importmap">{"imports":{"three":"https://unpkg.com/three@0.160.0/build/three.module.js","three/addons/":"https://unpkg.com/three@0.160.0/examples/jsm/"}}</script>
<script type="module">
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
const scene=new THREE.Scene();
scene.background=new THREE.Color(0x05070d);
const camera=new THREE.PerspectiveCamera(50,innerWidth/innerHeight,0.01,2000);
camera.position.set(18,12,22);
const renderer=new THREE.WebGLRenderer({antialias:true});
renderer.setSize(innerWidth,innerHeight);
renderer.localClippingEnabled=true;
document.body.appendChild(renderer.domElement);
const controls=new OrbitControls(camera,renderer.domElement);
controls.enableDamping=true;
const plane=new THREE.Plane(new THREE.Vector3(1,0,0),-8);
let points=null,autoRotate=true,current='target';
const M_E=5.9724e24;
function colorOf(id){
 if(id===400)return [0.78,0.45,0.18];
 if(id===402)return [0.62,0.68,0.80];
 return [0.5,0.5,0.5];
}
async function load(body){
 current=body;
 document.getElementById('hud').textContent='불러오는 중…';
 const r=await fetch('/api/ic/particles/'+body);
 const d=await r.json();
 const m=d.meta;
 const pos=new Float32Array(d.positions);
 const n=d.ids.length;
 const col=new Float32Array(n*3);
 for(let i=0;i<n;i++){const c=colorOf(d.ids[i]);col[3*i]=c[0];col[3*i+1]=c[1];col[3*i+2]=c[2];}
 if(points){scene.remove(points);points.geometry.dispose();points.material.dispose();}
 const g=new THREE.BufferGeometry();
 g.setAttribute('position',new THREE.BufferAttribute(pos,3));
 g.setAttribute('color',new THREE.BufferAttribute(col,3));
 const mat=new THREE.PointsMaterial({size:0.045,vertexColors:true,clippingPlanes:[plane],clipShadows:true});
 points=new THREE.Points(g,mat);
 scene.add(points);
 const matCounts=Object.entries(m.materials).map(([k,v])=>k+':'+v).join(' / ');
 document.getElementById('hud').innerHTML=
  '<b>'+m.label+'</b> · 상태: <b>정착 전 초기 조건</b><br>'+
  '입자 수 '+m.n.toLocaleString()+' · 질량 '+(m.mass*1e24/M_E).toFixed(4)+' M⊕<br>'+
  'MaterialID '+matCounts+'<br><span style="color:#9fb3c8">'+m.note+' · 원본 HDF5 읽기 전용</span>';
 document.getElementById('b_target').className=(body==='target')?'on':'';
 document.getElementById('b_impactor').className=(body==='impactor')?'on':'';
}
document.getElementById('b_target').onclick=()=>load('target');
document.getElementById('b_impactor').onclick=()=>load('impactor');
document.getElementById('b_rot').onclick=(e)=>{autoRotate=!autoRotate;e.target.className=autoRotate?'on':'';};
document.getElementById('clip').oninput=(e)=>{
 const v=parseFloat(e.target.value);
 plane.constant=-v;
 document.getElementById('clipv').textContent=(v>=7.9)?'전체':v.toFixed(1);
};
addEventListener('resize',()=>{camera.aspect=innerWidth/innerHeight;camera.updateProjectionMatrix();renderer.setSize(innerWidth,innerHeight);});
function tick(){
 requestAnimationFrame(tick);
 if(autoRotate&&points)points.rotation.y+=0.002;
 controls.update();
 renderer.render(scene,camera);
}
load('target');tick();
</script></body></html>
"""
''' % (ic_dir,)

import re as _re
_m = _re.search(r"^\s*if\s+__name__\s*==\s*['\"]__main__['\"]\s*:", src, _re.M)
idx = _m.start() if _m else -1
if idx == -1:
    new = src + "\n\n" + block + "\n"
    print("WARN: __main__ 가드를 찾지 못해 파일 끝에 추가했다.")
else:
    new = src[:idx] + block + "\n\n" + src[idx:]

open(app_path, "w", encoding="utf-8").write(new)
print("삽입 완료:", app_path)
PYEOF

# 구문·import 검증
"$PY" -m py_compile "$APP" || { cp "$BAK" "$APP"; echo "FAIL: py_compile 실패. 백업으로 자동 복구함: $BAK"; exit 1; }
cd "$VIEWER_DIR" && "$PY" -c "import app; print('IMPORT OK, routes:', len(app.app.url_map._rules))" || { cp "$BAK" "$APP"; echo "FAIL: import 실패. 백업으로 자동 복구함: $BAK"; exit 1; }

echo
echo "완료. 기존 서버가 실행 중이면 재시작해야 새 라우트가 적용됩니다."
echo "  예: 기존 PID 확인 후 종료 → cd $VIEWER_DIR && $PY app.py &"
echo "  접속: http://127.0.0.1:8765/ic  (기존 충돌 뷰어는 / 그대로)"
echo "되돌리기: cp $BAK $APP"
