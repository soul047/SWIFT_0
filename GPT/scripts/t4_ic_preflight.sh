#!/usr/bin/env bash
# T4 preflight for the T10 settled bodies (read-only). Manus, 2026-12-02.
# No SWIFT run, no HDF5/YAML modification. Only /tmp log.
set -u
IMPACT=${IMPACT:-/home/soulm/SWIFT}
SETTLE=${SETTLE:-/home/soulm/SWIFT-settling-build}
T10_BASE=${T10_BASE:-$SETTLE/examples/Planetary}
T10_TARGET_DIR=${T10_TARGET_DIR:-$T10_BASE/settling_run_20261201a_target}
T10_IMPACTOR_DIR=${T10_IMPACTOR_DIR:-$T10_BASE/settling_run_20261201a_impactor}
DEMO_RUN=${DEMO_RUN:-$IMPACT/examples/Planetary/DemoImpactRun2}
DEMO_YAML=${DEMO_YAML:-$DEMO_RUN/demo_impact_n50.yml}
DEMO_HDF5=${DEMO_HDF5:-$DEMO_RUN/demo_impact_n50.hdf5}
SWIFT_BIN=${SWIFT_BIN:-$IMPACT/swift}
T4_RUN_DIR=${T4_RUN_DIR:-$IMPACT/examples/Planetary/DemoImpactRun3}
T4_YAML=${T4_YAML:-$T4_RUN_DIR/demo_impact_n50.yml}
T4_B_DEG=${T4_B_DEG:-45}
T4_VC_ESC=${T4_VC_ESC:-1}
T4_T_CONTACT=${T4_T_CONTACT:-3600}
T4_R_QUANTILE=${T4_R_QUANTILE:-99}
LOG=/tmp/t4_ic_preflight_$(date +%Y%m%d_%H%M%S).log
PY=${T4_PYTHON:-}
if [ -z "$PY" ]; then
  for c in "$IMPACT/examples/Planetary/DemoImpact/.venv/bin/python" "$SETTLE/examples/Planetary/DemoImpact/.venv/bin/python"; do
    if [ -x "$c" ] && "$c" -c "import h5py" >/dev/null 2>&1; then PY="$c"; break; fi
  done
fi
[ -z "$PY" ] && PY=python3
OUT=/tmp/t4_out_$$.txt
export IMPACT SETTLE T10_TARGET_DIR T10_IMPACTOR_DIR DEMO_RUN DEMO_YAML DEMO_HDF5 SWIFT_BIN T4_RUN_DIR T4_YAML T4_B_DEG T4_VC_ESC T4_T_CONTACT T4_R_QUANTILE T4_PYTHON_RESOLVED="$PY"
echo "T4 사전검증 — T10 정착 산출물 기반 (읽기 전용)"
echo "시작: $(date -Iseconds)"
echo "Python: $PY"
"$PY" - > "$OUT" 2>&1 <<'PYEOF'
import os,sys,glob,re,hashlib,subprocess
import numpy as np
try:
    import h5py
except Exception as e:
    print("FAIL | python | h5py 없음: %s"%e); sys.exit(1)
G=6.67430e-11; M_E=5.9724e24; R_E=6.3710e6
P=F=W=I=0
def emit(tag,area,msg):
    global P,F,W,I
    print("%s | %s | %s"%(tag,area,msg))
    if tag=="PASS": P+=1
    elif tag=="FAIL": F+=1
    elif tag=="WARN": W+=1
    else: I+=1
def sec(n,t): print("\n==== [%s] %s"%(n,t))
def sha(path):
    h=hashlib.sha256()
    with open(path,"rb") as f:
        for c in iter(lambda:f.read(1<<20),b""): h.update(c)
    return h.hexdigest()
def gv(v):
    return float(np.asarray(v).reshape(-1)[0])
def units_of(f):
    u=f["Units"].attrs
    return dict(m=gv(u["Unit mass in cgs (U_M)"])*1e-3,
                l=gv(u["Unit length in cgs (U_L)"])*1e-2,
                t=gv(u["Unit time in cgs (U_t)"]))

def yaml_parse(path):
    d={}; sec=None
    for line in open(path,encoding="utf-8",errors="replace"):
        s=line.rstrip("\n"); o=""; q=None
        for ch in s:
            if q:
                o+=ch
                if ch==q: q=None
            else:
                if ch in "'\"": q=ch; o+=ch
                elif ch=="#": break
                else: o+=ch
        s=o.rstrip()
        if not s.strip(): continue
        ind=len(s)-len(s.lstrip(" ")); t=s.strip()
        if ind==0 and t.endswith(":"): sec=t[:-1].strip(); continue
        if ind>0 and ":" in t:
            k,v=t.split(":",1); k=k.strip(); v=v.strip().strip("'\"")
            if sec: d[sec+":"+k]=v
    return d

def find_snapshot(d):
    files=sorted(glob.glob(os.path.join(d,"snapshots","*.hdf5")))
    if not files: files=sorted(glob.glob(os.path.join(d,"*.hdf5")))
    rows=[]
    for p in files:
        try:
            with h5py.File(p,"r") as f: t=gv(f["Header"].attrs["Time"])
        except Exception: t=None
        rows.append((t,p))
    rows=[r for r in rows if r[0] is not None]
    if not rows: return None,None,[]
    rows.sort(key=lambda r:r[0])
    return rows[-1][1],rows[-1][0],rows

def load_body(path,label):
    f=h5py.File(path,"r")
    out={"path":path,"label":label,"file":f}
    for g in ["Header","Units","PartType0"]:
        if g not in f: emit("FAIL","hdf5",label+": 그룹 %s 없음"%g); return None
    out["box"]=gv(f["Header"].attrs.get("BoxSize",0))
    out["time"]=gv(f["Header"].attrs["Time"]) if "Time" in f["Header"].attrs else None
    out["units"]=units_of(f)
    p=f["PartType0"]; names=set(p.keys()); out["names"]=names
    # canonical input names, with output-name fallbacks
    req={"Coordinates":["Coordinates"],"Velocities":["Velocities"],"Masses":["Masses"],
         "MaterialIDs":["MaterialIDs"],"ParticleIDs":["ParticleIDs"],
         "SmoothingLength":["SmoothingLength","SmoothingLengths"],
         "InternalEnergy":["InternalEnergy","InternalEnergies"]}
    out["ds"]={}
    for want,cands in req.items():
        hit=next((c for c in cands if c in names),None)
        if hit is None:
            emit("FAIL","hdf5",label+": 필수 %s(또는 %s) 없음"%(want,"/".join(cands))); continue
        if hit!=want: emit("WARN","hdf5",label+": 입력명 %s 없음 → %s 사용(이름 변환 필요)"%(want,hit))
        out["ds"][want]=hit
    for k in ["Coordinates","Velocities","Masses","MaterialIDs","ParticleIDs"]:
        if k not in out["ds"]: return None
    u=out["units"]
    pos=p[out["ds"]["Coordinates"]][()].astype(np.float64)
    out["pos"]=(pos-0.5*out["box"])*u["l"]
    out["vel"]=p[out["ds"]["Velocities"]][()].astype(np.float64)*u["l"]/u["t"]
    out["m"]=p[out["ds"]["Masses"]][()].astype(np.float64)*u["m"]
    out["ids"]=p[out["ds"]["ParticleIDs"]][()].astype(np.int64)
    out["mat"]=p[out["ds"]["MaterialIDs"]][()].astype(np.int64)
    out["h"]=p[out["ds"]["SmoothingLength"]][()].astype(np.float64)*u["l"] if "SmoothingLength" in out["ds"] else None
    out["u"]=p[out["ds"]["InternalEnergy"]][()].astype(np.float64)*(u["l"]/u["t"])**2 if "InternalEnergy" in out["ds"] else None
    out["n"]=out["m"].size
    for nm,arr in [("pos",out["pos"]),("vel",out["vel"]),("m",out["m"])]:
        if not np.all(np.isfinite(arr)): emit("FAIL","hdf5",label+": %s에 NaN/Inf"%nm)
    out["com"]=(out["m"][:,None]*out["pos"]).sum(0)/out["m"].sum()
    out["vcom"]=(out["m"][:,None]*out["vel"]).sum(0)/out["m"].sum()
    out["r"]=np.linalg.norm(out["pos"]-out["com"],axis=1)
    out["spin"]=float((out["m"][:,None]*np.cross(out["pos"]-out["com"],out["vel"]-out["vcom"])).sum(0).dot(np.array([0,0,1.0])))
    out["vdisp"]=float(np.sqrt((out["m"][:,None]*(out["vel"]-out["vcom"])**2).sum()/out["m"].sum()))
    out["radii"]={}
    order=np.argsort(out["r"]); cum=np.cumsum(out["m"][order])/out["m"].sum()
    for q in [50,90,99]:
        out["radii"][q]=float(out["r"][order][np.searchsorted(cum,q/100)])
    out["radii"]["max"]=float(out["r"].max())
    out["mass"]=float(out["m"].sum())
    out["matfrac"]={int(k):float(out["m"][out["mat"]==k].sum()/out["mass"]) for k in np.unique(out["mat"])}
    return out

# ---------- 1. files ----------
sec(1,"T10 최종 스냅샷과 Git 상태")
for d in [os.environ["T10_TARGET_DIR"],os.environ["T10_IMPACTOR_DIR"]]:
    if not os.path.isdir(d): emit("FAIL","files","디렉터리 없음: %s"%d)
try:
    tp,tt,trows=find_snapshot(os.environ["T10_TARGET_DIR"])
    ip,it,irows=find_snapshot(os.environ["T10_IMPACTOR_DIR"])
except Exception as e:
    tp=ip=None; emit("FAIL","files","스냅샷 탐색 실패: %s"%e)
for lab,rows,chosen in [("target",trows if 'trows' in dir() else [],tp),("impactor",irows if 'irows' in dir() else [],ip)]:
    emit("INFO","files","%s 스냅샷 %d개"% (lab,len(rows)))
    for t,p in rows: emit("INFO","files","  %s t=%s %d B"%(os.path.basename(p),t,os.path.getsize(p)))
    if chosen:
        emit("PASS","files","%s 최종(시간 최대): %s t=%s %d B sha256=%s"%(lab,os.path.basename(chosen),trows[-1][0] if lab=="target" else irows[-1][0],os.path.getsize(chosen),sha(chosen)))
        emit("INFO","files","%s mtime=%s"%(lab,__import__("datetime").datetime.fromtimestamp(os.path.getmtime(chosen)).isoformat()))
if not tp or not ip:
    emit("FAIL","files","두 최종 스냅샷이 필요"); print("\n요약: FAIL (파일 없음)"); sys.exit(1)
pre={p:sha(p) for p in [tp,ip]}

# ---------- 2. structure/units ----------
sec(2,"HDF5 구조·단위·입자")
T=load_body(tp,"target"); I_=load_body(ip,"impactor")
if not T or not I_: emit("FAIL","hdf5","본체 로드 실패"); print("\n요약: FAIL"); sys.exit(1)
for b in [T,I_]:
    emit("INFO","hdf5","%s: N=%d m=%.6f M_E time=%s box=%.3f (내부단위)"%(b["label"],b["n"],b["mass"]/M_E,b["time"],b["box"]))
    emit("INFO","hdf5","%s: PartType0 %s"%(b["label"],", ".join(sorted(b["names"]))))
    emit("INFO","hdf5","%s: MaterialID %s"%(b["label"],", ".join("%d:%.4f"%(k,v) for k,v in sorted(b["matfrac"].items()))))
    extra=set(int(x) for x in np.unique(b["mat"]))-{400,402}
    if extra: emit("FAIL","materials","%s: 예상 밖 MaterialID %s"%(b["label"],sorted(extra)))
    else: emit("PASS","materials","%s: MaterialID {400,402} 부분집합"%b["label"])
    emit("INFO","hdf5","%s: COM=%s m, Vcom=%s m/s, 내부속도RMS=%.3e m/s"%(b["label"],np.round(b["com"],1).tolist(),np.round(b["vcom"],3).tolist(),b["vdisp"]))
    emit("INFO","hdf5","%s: R50/R90/R99/max = %s m"%(b["label"],[round(b["radii"][q]/R_E,4) for q in [50,90,99]]+[round(b["radii"]["max"]/R_E,4)]))
    if "Entropies" in b["names"]: emit("INFO","hdf5","%s: Entropies 존재(impact fixed entropy 비활성, 입력 불필요)"%b["label"])
for k in ["m","l","t"]:
    if abs(T["units"][k]-I_["units"][k])>0: emit("FAIL","units","target/impactor Unit %s 불일치: %g vs %g"%(k,T["units"][k],I_["units"][k]))
if T["box"]!=I_["box"]: emit("FAIL","units","BoxSize 불일치: %g vs %g"%(T["box"],I_["box"]))
else: emit("PASS","units","target/impactor 단위·BoxSize 일치")
# required singular names already warned in load_body; ensure both have them
for b in [T,I_]:
    for k in ["SmoothingLength","InternalEnergy"]:
        if k not in b["ds"]: emit("FAIL","hdf5","%s: %s 사용 불가"%(b["label"],k))

# ---------- 3. combine ----------
sec(3,"결합 가능성·ParticleID·공식 Demo 비교")
def dup(a):
    u,c=np.unique(a,return_counts=True); return int((c>1).sum()), int(c.max())
dt,mt_=dup(T["ids"]); di,mi_=dup(I_["ids"])
if dt: emit("FAIL","combine","target 내부 ParticleID 중복 %d종(최대 %d회)"%(dt,mt_))
else: emit("PASS","combine","target 내부 ParticleID 고유")
if di: emit("FAIL","combine","impactor 내부 ParticleID 중복 %d종(최대 %d회)"%(di,mi_))
else: emit("PASS","combine","impactor 내부 ParticleID 고유")
common=np.intersect1d(T["ids"],I_["ids"])
if common.size: emit("WARN","combine","두 본체 ParticleID 교집합 %d개 — 결합 시 재부여 필요"%common.size)
else: emit("PASS","combine","두 본체 ParticleID 교집합 없음")
for a,b in [(T,I_)]:
    if a["ds"].keys()!=b["ds"].keys(): emit("WARN","combine","필수 데이터셋 매핑 차이: %s vs %s"%(a["ds"],b["ds"]))
emit("INFO","combine","예상 결합 N=%d, M=%.6f M_E"%(T["n"]+I_["n"],(T["mass"]+I_["mass"])/M_E))
if os.path.isfile(os.environ["DEMO_HDF5"]):
    try:
        with h5py.File(os.environ["DEMO_HDF5"],"r") as df:
            dg=df["PartType0"]; dnames=set(dg.keys()); dn=gv(df["Header"].attrs["BoxSize"])
            emit("INFO","demo","공식 demo: N=%d box=%g units=%s"%(dg["Masses"].size,dn,units_of(df)))
            emit("INFO","demo","공식 demo 데이터셋: %s"%", ".join(sorted(dnames)))
            emit("INFO","demo","T10 대비 추가: %s"%(", ".join(sorted(dnames-T["names"])) or "없음"))
            emit("INFO","demo","T10 대비 누락: %s"%(", ".join(sorted(T["names"]-dnames)) or "없음"))
            if abs(dn-T["box"])>0: emit("WARN","demo","BoxSize 차이: demo %g vs T10 %g"%(dn,T["box"]))
            if units_of(df)!=T["units"]: emit("WARN","demo","Units 차이: demo %s vs T10 %s"%(units_of(df),T["units"]))
            else: emit("PASS","demo","공식 demo와 T10 Units 일치")
    except Exception as e: emit("WARN","demo","공식 demo 비교 실패: %s"%e)
else: emit("INFO","demo","공식 demo HDF5 없음: %s"%os.environ["DEMO_HDF5"])

# ---------- 4. physics ----------
sec(4,"충돌 초기조건 물리 검증 (배치 가정은 미확정)")
B=float(os.environ["T4_B_DEG"]); VC=float(os.environ["T4_VC_ESC"]); TC=float(os.environ["T4_T_CONTACT"]); Q=int(os.environ["T4_R_QUANTILE"])
emit("WARN","physics","배치 가정: B=%.3f°, v_c=%.3f v_esc, t=%.1f s, R=R%d — T4 티켓 명목값이며 사용자 승인 전 공식 조건 아님"%(B,VC,TC,Q))
Rt=T["radii"].get(Q,T["radii"][99]); Ri=I_["radii"].get(Q,I_["radii"][99])
Mt,Mi=T["mass"],I_["mass"]; rc=Rt+Ri
try:
    import woma
    pos_i,vel_i=woma.impact_pos_vel_b_v_c_t(b=np.sin(np.radians(B)),v_c=VC,units_v_c="v_esc",t=TC,R_t=Rt,R_i=Ri,M_t=Mt,M_i=Mi)
    pos_i=np.asarray(pos_i,dtype=float); vel_i=np.asarray(vel_i,dtype=float)
    emit("PASS","physics","WoMa impact_pos_vel_b_v_c_t 실행: pos_i=%s m, vel_i=%s m/s"%(np.round(pos_i,1).tolist(),np.round(vel_i,3).tolist()))
except Exception as e:
    emit("FAIL","physics","WoMa 배치 계산 실패: %s"%e); pos_i=vel_i=None
if pos_i is not None:
    pos_t=np.zeros(3); vel_t=np.zeros(3)
    com=(Mt*pos_t+Mi*pos_i)/(Mt+Mi); vcom=(Mt*vel_t+Mi*vel_i)/(Mt+Mi)
    pos_t-=com; pos_i-=com; vel_t-=vcom; vel_i-=vcom
    dr=pos_i-pos_t; dv=vel_i-vel_t; d=float(np.linalg.norm(dr)); vrel=float(np.linalg.norm(dv))
    mu=G*(Mt+Mi); vesc_d=np.sqrt(2*mu/d); vesc_c=np.sqrt(2*mu/rc)
    h=float(np.linalg.norm(np.cross(dr,dv))); b=h/vesc_c
    ang=float(np.degrees(np.arcsin(min(1,b/rc))))
    # RK4 time to contact
    r=dr.copy(); v=dv.copy(); dt=0.5; t=0.0
    acc=lambda x:-G*(Mt+Mi)*x/np.linalg.norm(x)**3
    while np.linalg.norm(r)>rc and t<20000:
        k1v,k1r=acc(r),v; k2v,k2r=acc(r+.5*dt*k1r),v+.5*dt*k1v
        k3v,k3r=acc(r+.5*dt*k2r),v+.5*dt*k2v; k4v,k4r=acc(r+dt*k3r),v+dt*k3v
        v=v+dt/6*(k1v+2*k2v+2*k3v+k4v); r=r+dt/6*(k1r+2*k2r+2*k3r+k4r); t+=dt
    emit("INFO","physics","분리거리=%.3f R_E (%.1f km), 상대속도=%.4f km/s, v_esc(d)=%.4f km/s"%(d/R_E,d/1e3,vrel/1e3,vesc_d/1e3))
    emit("INFO","physics","충돌변수 b=%.6f (b/r_c=%.6f), 충돌각=%.4f°, 접촉속도=%.4f km/s"%(b,b/rc,ang,vesc_c/1e3))
    emit("INFO","physics","최초 접촉까지 RK4=%.1f s (가정 %.0f s), 근점 q=%.1f km, r_c=%.1f km"%(t,TC,h*h/(2*mu)/1e3,rc/1e3))
    if d<=rc: emit("FAIL","physics","초기 위치에서 이미 중첩: d=%.1f km <= r_c=%.1f km"%(d/1e3,rc/1e3))
    else: emit("PASS","physics","초기 중첩 없음: d=%.1f km > r_c=%.1f km"%(d/1e3,rc/1e3))
    if abs(vesc_d-vrel)/vesc_d>0.01: emit("WARN","physics","상대속도와 국소 탈출속도 차이 %.3f%%"%(100*(vrel-vesc_d)/vesc_d))
    if abs(b/rc-np.sin(np.radians(B)))>0.01: emit("WARN","physics","b/r_c가 sin(B)와 차이: %.6f vs %.6f"%(b/rc,np.sin(np.radians(B))))
    # build copies and check COM/momentum
    pt=T["pos"]-T["com"]+pos_t; pi=I_["pos"]-I_["com"]+pos_i
    vt=T["vel"]-T["vcom"]+vel_t; vi=I_["vel"]-I_["vcom"]+vel_i
    mall=np.concatenate([T["m"],I_["m"]]); pall=np.vstack([pt,pi]); vall=np.vstack([vt,vi])
    ctot=(mall[:,None]*pall).sum(0)/mall.sum(); ptot=(mall[:,None]*vall).sum(0)
    emit("INFO","physics","결합 후 총 COM=%s m (|r|=%.3e m), 총운동량=%s kg m/s (|p|=%.3e)"%(np.round(ctot,3).tolist(),np.linalg.norm(ctot),np.round(ptot,3).tolist(),np.linalg.norm(ptot)))
    if np.linalg.norm(ctot)>1e3: emit("FAIL","physics","총 COM 원점 이탈 %.3e m"%np.linalg.norm(ctot))
    else: emit("PASS","physics","총 COM 원점 근처")
    pscale=mall.sum()*np.linalg.norm(vall,axis=1).max()
    if np.linalg.norm(ptot)>1e-6*pscale: emit("FAIL","physics","총 운동량 잔차 %.3e (규모 %.3e)"%(np.linalg.norm(ptot),pscale))
    else: emit("PASS","physics","총 운동량 0 근처")
    for lab,b,pt_,vt_ in [("target",T,pt,vt),("impactor",I_,pi,vi)]:
        cb=(b["m"][:,None]*pt_).sum(0)/b["m"].sum(); vb=(b["m"][:,None]*vt_).sum(0)/b["m"].sum()
        emit("INFO","physics","%s 결합 후 COM=%s, V=%s m/s"%(lab,np.round(cb,1).tolist(),np.round(vb,3).tolist()))
    # energy budget
    ke=0.5*(T["m"][:,None]*(vt-vel_t)**2).sum()+0.5*(I_["m"][:,None]*(vi-vel_i)**2).sum()
    ke_orb=0.5*(Mt*Mi/(Mt+Mi))*vrel**2
    pe=-G*Mt*Mi/d
    emit("INFO","physics","에너지: 내부 KE=%.3e J, 궤도 KE=%.3e J, 상호 PE=%.3e J"%(ke,ke_orb,pe))
    # overlap sensitivity
    for q in [50,90,99]:
        rq=T["radii"][q]+I_["radii"][q]
        emit("INFO","physics","R%d 접촉 반경=%.1f km, d/r=%.4f"%(q,rq/1e3,d/rq))

# ---------- 5. EOS / YAML / binary / output ----------
sec(5,"EOS·YAML·바이너리·출력 경로")
imp=os.environ["IMPACT"]
yamlp=os.environ["DEMO_YAML"]
kv=yaml_parse(yamlp) if os.path.isfile(yamlp) else {}
if kv:
    emit("INFO","yaml","템플릿 YAML: %s (키 %d개)"%(yamlp,len(kv)))
    fname=kv.get("InitialConditions:file_name","")
    if fname:
        ipath=fname if os.path.isabs(fname) else os.path.normpath(os.path.join(os.environ["DEMO_RUN"],fname))
        if os.path.isfile(ipath): emit("PASS","yaml","InitialConditions 파일 존재: %s"%ipath)
        else: emit("FAIL","yaml","InitialConditions 파일 없음: %s"%ipath)
        if "demo_impact_n50.hdf5"==os.path.basename(fname): emit("WARN","yaml","템플릿 InitialConditions:file_name=%s — 공식 demo 입력, T4용 새 YAML/입력으로 교체 필요"%fname)
    for k in ["TimeIntegration:time_end","Snapshots:basename","Snapshots:time_first","Snapshots:delta_time","Snapshots:subdir","Statistics:delta_time","Restarts:enable"]:
        if k in kv: emit("INFO","yaml","%s = %s"%(k,kv[k]))
    if kv.get("Snapshots:subdir","")=="snapshots": emit("PASS","yaml","Snapshots.subdir=snapshots")
else:
    emit("WARN","yaml","템플릿 YAML 없음: %s"%yamlp)
# T4 YAML candidate
if os.path.isfile(os.environ["T4_YAML"]):
    emit("INFO","yaml","T4 후보 YAML 존재: %s (실행 전 경로·입력 재검증 필요)"%os.environ["T4_YAML"])
else:
    emit("WARN","yaml","T4 YAML 미작성: %s — 별도 생성·승인 필요"%os.environ["T4_YAML"])
# EOS files from template YAML, resolved relative to DemoImpactRun2
hdrp=os.path.join(imp,"src/equation_of_state/planetary/equation_of_state.h")
sesp=os.path.join(imp,"src/equation_of_state/planetary/sesame.h")
hdr=open(hdrp,encoding="utf-8",errors="replace").read() if os.path.isfile(hdrp) else ""
ses=open(sesp,encoding="utf-8",errors="replace").read() if os.path.isfile(sesp) else ""
pkeys=set(re.findall(r'"EoS:([A-Za-z0-9_]+)"',hdr))
for k,v in sorted(kv.items()):
    if k.startswith("EoS:"):
        key=k.split(":",1)[1]
        if key in pkeys: emit("PASS","eos","EoS:%s — 파서 소스 인식"%key)
        else: emit("FAIL","eos","EoS:%s — 파서 소스 미인식"%key)
for k,v in sorted(kv.items()):
    if k.startswith("EoS:") and k.endswith("_table_file") and v:
        path=v if os.path.isabs(v) else os.path.normpath(os.path.join(os.environ["DEMO_RUN"],v))
        if not (os.path.isfile(path) and os.access(path,os.R_OK)):
            emit("FAIL","eos","EOS 없음/읽기 불가: %s"%path); continue
        emit("INFO","eos","%s: %d B sha256=%s"%(path,os.path.getsize(path),sha(path)))
        try:
            lines=open(path,encoding="utf-8",errors="replace").read().splitlines()
            toks="\n".join(lines[12:]).split() if len(lines)>=12 else []
            if len(toks)<3: emit("FAIL","eos","%s: 헤더/토큰 부족"%os.path.basename(path)); continue
            ver,nr,nt=int(toks[0]),int(toks[1]),int(toks[2])
            need=3+nr+nt+4*nr*nt
            name=key[len("planetary_"):-len("_table_file")] if key.startswith("planetary_") else key
            m=re.search(r'set_'+re.escape(name)+r'\s*\([^)]*\)\s*\{[^}]*?version_date\s*=\s*(\d+)',ses,re.S) if ses else None
            ev=int(m.group(1)) if m else None
            if ev is not None and ev!=0 and ver!=ev: emit("FAIL","eos","%s: 버전 %d != 기대 %d"%(os.path.basename(path),ver,ev)); continue
            if nr<=0 or nt<=0: emit("FAIL","eos","%s: 격자 크기 잘못됨"%os.path.basename(path)); continue
            if len(toks)<need: emit("FAIL","eos","%s: 토큰 부족(필요 %d, 확보 %d)"%(os.path.basename(path),need,len(toks))); continue
            emit("PASS","eos","%s: version=%d nr=%d nt=%d 토큰=%d"%(os.path.basename(path),ver,nr,nt,len(toks)))
        except Exception as e: emit("FAIL","eos","%s: 파싱 실패 %s"%(os.path.basename(path),e))
# material mapping from source enum
try:
    factor=int(re.search(r'eos_planetary_type_factor\s+(\d+)',hdr).group(1)); aneos=int(re.search(r'eos_planetary_type_ANEOS\s*=\s*(\d+)',hdr).group(1))
    def mid(n):
        m=re.search(r'eos_planetary_id_'+n+r'\s*=\s*eos_planetary_type_ANEOS\s*\*\s*eos_planetary_type_factor(?:\s*\+\s*(\d+))?',hdr)
        return aneos*factor+int(m.group(1) or 0)
    if mid("ANEOS_forsterite")==400 and mid("ANEOS_Fe85Si15")==402: emit("PASS","materials","소스 enum: 400=forsterite, 402=Fe85Si15")
    else: emit("FAIL","materials","소스 enum 계산 불일치")
except Exception as e: emit("FAIL","materials","enum 계산 실패: %s"%e)
# binary/build
binp=os.environ["SWIFT_BIN"]
if os.path.isfile(binp):
    emit("INFO","bin","%s: %d B sha256=%s"%(binp,os.path.getsize(binp),sha(binp)))
    if os.access(binp,os.X_OK): emit("PASS","bin","실행 권한 있음")
    else: emit("FAIL","bin","실행 권한 없음")
    cfg=os.path.join(imp,"config.h")
    if os.path.isfile(cfg):
        c=open(cfg,encoding="utf-8",errors="replace").read()
        if re.search(r'^#define\s+EOS_PLANETARY\s+1',c,re.M): emit("PASS","build","EOS_PLANETARY=1")
        else: emit("FAIL","build","EOS_PLANETARY 정의 없음")
        if re.search(r'^#define\s+PLANETARY_FIXED_ENTROPY',c,re.M): emit("FAIL","build","PLANETARY_FIXED_ENTROPY 정의됨(impact에는 비활성 필요)")
        else: emit("PASS","build","PLANETARY_FIXED_ENTROPY 미정의")
    else: emit("WARN","build","config.h 없음: %s"%cfg)
    if "EoS:planetary_use_ANEOS_forsterite" in subprocess.run(["strings","-a",binp],capture_output=True,text=True).stdout: emit("PASS","build","바이너리에 ANEOS forsterite EoS 문자열")
    else: emit("WARN","build","바이너리 EoS 문자열 미확인")
else: emit("FAIL","bin","바이너리 없음: %s"%binp)
# output proposal
run=os.environ["T4_RUN_DIR"]
if os.path.exists(run): emit("FAIL","output","제안 T4 RUN_DIR 이미 존재 — 덮어쓰기 위험: %s"%run)
else:
    par=os.path.dirname(run)
    if os.path.isdir(par) and os.access(par,os.W_OK): emit("PASS","output","새 RUN_DIR 제안 가능(미생성, 부모 쓰기 가능): %s"%run)
    else: emit("FAIL","output","부모 디렉터리 없음/쓰기 불가: %s"%par)
for p in [os.environ["DEMO_RUN"],os.environ["T10_TARGET_DIR"],os.environ["T10_IMPACTOR_DIR"]]:
    if os.path.isdir(p): emit("PASS","output","보존 확인: %s"%p)
    else: emit("WARN","output","디렉터리 없음: %s"%p)
emit("INFO","output","예상: 입력=새 결합 HDF5(미생성), 스냅샷=%s/snapshots, statistics=%s/statistics.txt"%(run,run))
# read-only proof
for p,h0 in pre.items():
    if sha(p)!=h0: emit("FAIL","readonly","원본 변경 감지: %s"%p)
if not any(sha(p)!=h0 for p,h0 in pre.items()): emit("PASS","readonly","T10 원본 SHA-256 불변(읽기 전용)")
PYEOF
cat "$OUT"; cp "$OUT" "$LOG"; rm -f "$OUT"
P=$(grep -c '^PASS' "$LOG"); F=$(grep -c '^FAIL' "$LOG"); W=$(grep -c '^WARN' "$LOG"); I=$(grep -c '^INFO' "$LOG")
echo; echo "==== 요약"
echo "PASS=$P FAIL=$F WARN=$W INFO=$I"
echo "로그: $LOG"
echo "끝: $(date -Iseconds)"
if [ "$F" -gt 0 ]; then echo "판정: FAIL — 입력 또는 환경 수정 필요"; exit 1; fi
if [ "$W" -gt 0 ]; then echo "판정: CONDITIONAL PASS — 미확정 조건/변환 승인 필요"; exit 2; fi
echo "판정: PASS — T4 실행 준비 완료"; exit 0
