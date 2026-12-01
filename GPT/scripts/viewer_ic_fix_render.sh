#!/usr/bin/env bash
################################################################################
# universe_simulator IC 뷰어 렌더링 수정 (v2)
#
# 원인: WoMa 저장 시 좌표가 박스 중심으로 이동한다(A2_pos += boxsize/2).
#       행성 중심은 약 (31.855, 31.855, 31.855), 반경 약 6.4 단위(1e8 cm).
#       v1 뷰어는 카메라가 원점을 보고, clipping 평면이 x<8을 잘라 전부 사라졌다.
#
# 수정: 확장 블록 전체를 v2로 교체한다.
#   - 클라이언트에서 중심 제거 후 반경 R 계산
#   - 카메라를 R 기준으로 배치, near/far 재설정
#   - 단면 슬라이더 범위 [-R*1.05, +R*1.05], 기본값 전체
#   - 점 크기 R 비례, canvas 고정 배치
#
# 실행: bash viewer_ic_fix_render.sh
# 되돌리기: cp app.py.bak_ICRENDER_<시각> app.py
#
# 작성: Manus, 2026-12-01
################################################################################
set -u

VIEWER_DIR="/home/soulm/SWIFT/universe_simulator"
APP="$VIEWER_DIR/app.py"
VENV="/home/soulm/SWIFT/examples/Planetary/DemoImpact/.venv"
PY="$VENV/bin/python"
PORT=8765
PIDFILE="/tmp/swift-viewer-${PORT}.pid"
LOG="/tmp/swift-viewer-${PORT}.log"
STAMP=$(date +%Y%m%d_%H%M%S)

if [ ! -f "$APP" ]; then echo "FAIL: app.py 없음: $APP"; exit 2; fi
if [ ! -x "$PY" ]; then echo "FAIL: venv python 없음"; exit 2; fi

BAK="$APP.bak_ICRENDER_$STAMP"
cp -n "$APP" "$BAK" || { echo "FAIL: 백업 실패"; exit 2; }
echo "백업: $BAK"

"$PY" - "$APP" <<'PYEOF'
import sys

path = sys.argv[1]
src = open(path, encoding="utf-8").read()
marker = "# === IC VIEWER EXTENSION (Manus 2026-12-01) ==="
i = src.find(marker)
if i == -1:
    print("NO_MARKER: 확장 블록이 없습니다. viewer_ic_extension.sh를 먼저 실행하세요.")
    sys.exit(2)

head = src[:i].rstrip() + "\n\n"
block = marker + r'''
import os as _ic_os
from flask import Response as _IcResponse, jsonify as _ic_jsonify

IC_DIR = "/home/soulm/SWIFT-settling-build/examples/Planetary/IC_run_20261201a"
IC_BODIES = {
    "target": {"file": "demo_target_n50.hdf5", "label": "원시지구 (proto-Earth)",
               "mass_e": 0.887, "note": "WoMa/SEAGen 자체 생성 초기 조건"},
    "impactor": {"file": "demo_impactor_n50.hdf5", "label": "테이아 (Theia)",
                 "mass_e": 0.133, "note": "WoMa/SEAGen 자체 생성 초기 조건"},
}


def _ic_load(body):
    import h5py
    meta = IC_BODIES[body]
    p = _ic_os.path.join(IC_DIR, meta["file"])
    with h5py.File(p, "r") as f:
        g = f["PartType0"]
        x = g["Coordinates"][:].astype("float32")
        m = g["Masses"][:]
        ids = g["MaterialIDs"][:].astype("int32") if "MaterialIDs" in g else None
    return x, m, ids


@app.route("/api/ic/list")
def ic_list():
    out = {}
    for k, v in IC_BODIES.items():
        p = _ic_os.path.join(IC_DIR, v["file"])
        out[k] = dict(v, exists=_ic_os.path.isfile(p), path=p)
    return _ic_jsonify(out)


@app.route("/api/ic/particles/<body>")
def ic_particles(body):
    if body not in IC_BODIES:
        return _ic_jsonify({"error": "unknown body"}), 404
    x, m, ids = _ic_load(body)
    import numpy as np
    if ids is not None:
        u, c = np.unique(ids, return_counts=True)
        mats = {int(a): int(b) for a, b in zip(u, c)}
    else:
        mats = {}
    meta = dict(IC_BODIES[body])
    meta.update(dict(n=int(len(m)), mass=float(m.sum()), materials=mats,
                     state="initial_condition"))
    return _ic_jsonify({"meta": meta, "positions": x.reshape(-1).tolist(),
                        "ids": ids.tolist() if ids is not None else []})


@app.route("/ic")
def ic_viewer():
    return _IcResponse(IC_HTML, mimetype="text/html")


IC_HTML = r"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8">
<title>SWIFT IC Viewer — proto-Earth / Theia</title>
<style>
 body{margin:0;background:#05070d;color:#dfe6f2;font-family:system-ui,sans-serif;overflow:hidden}
 canvas{position:fixed;top:0;left:0;z-index:0}
 #ui{position:fixed;top:10px;left:10px;z-index:5;background:rgba(10,14,24,.85);padding:12px 14px;border-radius:10px;font-size:13px;line-height:1.55}
 #ui button{margin-right:6px;padding:6px 10px;border:1px solid #3b4a66;background:#131a2a;color:#dfe6f2;border-radius:6px;cursor:pointer}
 #ui button.on{background:#2b6cb0;border-color:#63b3ed}
 #badge{display:inline-block;margin-left:6px;padding:2px 8px;border-radius:10px;background:#7b341e;color:#fbd38d;font-size:11px}
 #hud{position:fixed;bottom:10px;left:10px;z-index:5;background:rgba(10,14,24,.85);padding:10px 14px;border-radius:10px;font-size:13px}
 #hud b{color:#90cdf4}
 label{display:block;margin-top:6px}
 input[type=range]{width:180px;vertical-align:middle}
 #err{position:fixed;top:50%;width:100%;text-align:center;color:#feb2b2;z-index:6;display:none}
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
<div id="err"></div>
<script type="importmap">{"imports":{"three":"https://unpkg.com/three@0.160.0/build/three.module.js","three/addons/":"https://unpkg.com/three@0.160.0/examples/jsm/"}}</script>
<script type="module">
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
const scene=new THREE.Scene();
scene.background=new THREE.Color(0x05070d);
const camera=new THREE.PerspectiveCamera(50,innerWidth/innerHeight,0.01,2000);
const renderer=new THREE.WebGLRenderer({antialias:true});
renderer.setSize(innerWidth,innerHeight);
renderer.setPixelRatio(Math.min(devicePixelRatio,2));
renderer.localClippingEnabled=true;
document.body.appendChild(renderer.domElement);
const controls=new OrbitControls(camera,renderer.domElement);
controls.enableDamping=true;
const plane=new THREE.Plane(new THREE.Vector3(1,0,0),0);
let points=null,autoRotate=true,current='target';
const M_E=5.9724e24;
function colorOf(id){
 if(id===400)return [0.80,0.47,0.20];
 if(id===402)return [0.62,0.68,0.82];
 return [0.6,0.6,0.6];
}
function showError(msg){
 const e=document.getElementById('err');
 e.style.display='block';
 e.textContent=msg;
}
async function load(body){
 current=body;
 document.getElementById('hud').textContent='불러오는 중…';
 const r=await fetch('/api/ic/particles/'+body);
 const d=await r.json();
 const m=d.meta;
 const n=d.ids.length;
 const pos=new Float32Array(d.positions);
 if(n===0){showError('입자가 0개입니다.');return;}
 let cx=0,cy=0,cz=0;
 for(let i=0;i<pos.length;i+=3){cx+=pos[i];cy+=pos[i+1];cz+=pos[i+2];}
 cx/=n;cy/=n;cz/=n;
 let R=0;
 for(let i=0;i<pos.length;i+=3){
  pos[i]-=cx;pos[i+1]-=cy;pos[i+2]-=cz;
  const q=Math.sqrt(pos[i]*pos[i]+pos[i+1]*pos[i+1]+pos[i+2]*pos[i+2]);
  if(q>R)R=q;
 }
 const col=new Float32Array(n*3);
 for(let i=0;i<n;i++){const c=colorOf(d.ids[i]);col[3*i]=c[0];col[3*i+1]=c[1];col[3*i+2]=c[2];}
 if(points){scene.remove(points);points.geometry.dispose();points.material.dispose();}
 const g=new THREE.BufferGeometry();
 g.setAttribute('position',new THREE.BufferAttribute(pos,3));
 g.setAttribute('color',new THREE.BufferAttribute(col,3));
 const mat=new THREE.PointsMaterial({size:Math.max(R*0.006,0.01),vertexColors:true,clippingPlanes:[plane]});
 points=new THREE.Points(g,mat);
 scene.add(points);
 camera.near=Math.max(R/1000,0.001);
 camera.far=R*100;
 camera.position.set(R*1.8,R*1.2,R*2.1);
 camera.updateProjectionMatrix();
 controls.target.set(0,0,0);
 controls.update();
 const lim=R*1.05;
 const clip=document.getElementById('clip');
 clip.min=(-lim).toFixed(2);
 clip.max=lim.toFixed(2);
 clip.step=(R*0.005).toFixed(3);
 clip.value=(-lim).toFixed(2);
 plane.constant=lim;
 document.getElementById('clipv').textContent='전체';
 console.log('IC',body,'n=',n,'center=',cx.toFixed(2),cy.toFixed(2),cz.toFixed(2),'R=',R.toFixed(2));
 const matCounts=Object.entries(m.materials).map(([k,v])=>k+':'+v).join(' / ');
 document.getElementById('hud').innerHTML=
  '<b>'+m.label+'</b> · 상태: <b>정착 전 초기 조건</b><br>'+
  '입자 수 '+m.n.toLocaleString()+' · 질량 '+(m.mass*1e24/M_E).toFixed(4)+' M⊕<br>'+
  'MaterialID '+matCounts+'<br><span style="color:#9fb3c8">'+m.note+' · 원본 HDF5 읽기 전용</span>';
 document.getElementById('b_target').className=(body==='target')?'on':'';
 document.getElementById('b_impactor').className=(body==='impactor')?'on':'';
 showError('');
}
document.getElementById('b_target').onclick=()=>load('target');
document.getElementById('b_impactor').onclick=()=>load('impactor');
document.getElementById('b_rot').onclick=(e)=>{autoRotate=!autoRotate;e.target.className=autoRotate?'on':'';};
document.getElementById('clip').oninput=(e)=>{
 const v=parseFloat(e.target.value);
 plane.constant=-v;
 document.getElementById('clipv').textContent=(v<=parseFloat(e.target.min)+1e-6)?'전체':v.toFixed(1);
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
'''
open(path, "w", encoding="utf-8").write(head + block)
print("REPLACED: 확장 블록을 v2로 교체")
PYEOF

"$PY" -m py_compile "$APP" || { cp "$BAK" "$APP"; echo "FAIL: py_compile 실패. 복구: $BAK"; exit 1; }
cd "$VIEWER_DIR" && "$PY" -c "import app; print('IMPORT OK, routes:', len(app.app.url_map._rules))" || { cp "$BAK" "$APP"; echo "FAIL: import 실패. 복구: $BAK"; exit 1; }

if [ -f "$PIDFILE" ]; then kill "$(cat "$PIDFILE")" 2>/dev/null; fi
command -v fuser >/dev/null 2>&1 && fuser -k "${PORT}/tcp" 2>/dev/null
sleep 1
cd "$VIEWER_DIR" || exit 1
nohup "$PY" app.py > "$LOG" 2>&1 &
echo $! > "$PIDFILE"
sleep 3

NFAIL=0
for u in / /health /ic /api/ic/list /api/ic/particles/target /api/ic/particles/impactor; do
    code=$(curl -s -m 30 -o /dev/null -w "%{http_code}" "http://127.0.0.1:${PORT}${u}")
    if [ "$code" = "200" ]; then echo "PASS | HTTP $code | $u"; else echo "FAIL | HTTP $code | $u"; NFAIL=$((NFAIL+1)); fi
done

echo
echo "==== 좌표 범위 확인 (target, 첫 6개 값)"
curl -s -m 30 "http://127.0.0.1:${PORT}/api/ic/particles/target" | head -c 200
echo
if [ "$NFAIL" -ne 0 ]; then
    echo "FAIL=${NFAIL}. 서버 로그: $LOG"
    exit 1
fi
echo "라우트 정상. 브라우저에서 Ctrl+F5로 새로고침 후 http://127.0.0.1:${PORT}/ic 확인."
echo "되돌리기: cp $BAK $APP"
exit 0
