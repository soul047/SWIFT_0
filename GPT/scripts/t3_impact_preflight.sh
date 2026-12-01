#!/usr/bin/env bash
# T3 impact preflight (read-only). Manus, 2026-12-02.
# Checks YAML, HDF5, EOS tables, MaterialIDs, build flags and output paths
# against the SWIFT sources. Writes nothing except a /tmp log.
#
# Usage:
#   bash t3_impact_preflight.sh
# Env overrides:
#   SWIFT_TREE=/home/soulm/SWIFT
#   RUN_DIR=$SWIFT_TREE/examples/Planetary/DemoImpactRun2
#   YAML_FILE=$RUN_DIR/demo_impact_n50.yml
#   SWIFT_BIN=$SWIFT_TREE/swift
#   T3_PYTHON=/path/to/python-with-h5py
set -u

SWIFT_TREE=${SWIFT_TREE:-/home/soulm/SWIFT}
RUN_DIR=${RUN_DIR:-$SWIFT_TREE/examples/Planetary/DemoImpactRun2}
YAML_FILE=${YAML_FILE:-$RUN_DIR/demo_impact_n50.yml}
SWIFT_BIN=${SWIFT_BIN:-$SWIFT_TREE/swift}
LOG=/tmp/t3_impact_preflight_$(date +%Y%m%d_%H%M%S).log
# Python with h5py: explicit override, run-dir venv, or system python3.
PY=${T3_PYTHON:-}
if [ -z "$PY" ]; then
  for cand in "$RUN_DIR/../DemoImpact/.venv/bin/python" "$SWIFT_TREE/examples/Planetary/DemoImpact/.venv/bin/python"; do
    if [ -x "$cand" ] && "$cand" -c "import h5py" >/dev/null 2>&1; then PY="$cand"; break; fi
  done
fi
if [ -z "$PY" ]; then
  if python3 -c "import h5py" >/dev/null 2>&1; then PY=python3; else PY=python3; fi
fi
export T3_PYTHON_RESOLVED="$PY"

P=0; F=0; I=0; W=0
p(){ echo "PASS | $1 | $2"; P=$((P+1)); }
f(){ echo "FAIL | $1 | $2"; F=$((F+1)); }
i(){ echo "INFO | $1 | $2"; I=$((I+1)); }
w(){ echo "WARN | $1 | $2"; W=$((W+1)); }

section(){ echo; echo "==== [$1] $2"; }

# Extract "Section:key" value from the YAML (simple scalar parser).
yaml_get(){
  awk -v want_sec="$1" -v want_key="$2" '
    { line=$0; sub(/#.*/,"",line) }
    line ~ /^[A-Za-z0-9_]+:[[:space:]]*$/ { sec=$1; sub(/:.*/,"",sec); next }
    {
      if (sec==want_sec && match(line, /^[[:space:]]+[A-Za-z0-9_]+:/)) {
        k=line; sub(/^[[:space:]]+/,"",k); sub(/:.*/,"",k)
        if (k==want_key) {
          v=line; sub(/^[^:]*:[[:space:]]*/,"",v); sub(/[[:space:]]+$/,"",v)
          gsub(/^["\047]|["\047]$/,"",v); print v; exit
        }
      }
    }' "$YAML_FILE" 2>/dev/null
}

check_writable(){
  local path="$1" label="$2"
  if [ -d "$path" ]; then
    if [ -w "$path" ]; then p "$label" "디렉터리 존재·쓰기 가능: $path"
    else f "$label" "디렉터리 쓰기 불가: $path"; fi
  elif [ -e "$path" ]; then
    f "$label" "경로가 디렉터리가 아님: $path"
  else
    local parent; parent=$(dirname "$path")
    if [ -w "$parent" ]; then i "$label" "미생성(실행 시 생성 예상), 부모 쓰기 가능: $path"
    else f "$label" "미생성이고 부모도 쓰기 불가: $path"; fi
  fi
}

main(){
  echo "T3 Impact 사전검증 (읽기 전용)"
  echo "시작: $(date -Iseconds)"
  echo "로그: $LOG"

  section 1 "Git 상태"
  if git -C "$SWIFT_TREE" rev-parse --git-dir >/dev/null 2>&1; then
    i git "commit: $(git -C "$SWIFT_TREE" rev-parse HEAD 2>/dev/null)"
    i git "branch: $(git -C "$SWIFT_TREE" rev-parse --abbrev-ref HEAD 2>/dev/null)"
    local dirty; dirty=$(git -C "$SWIFT_TREE" status --porcelain 2>/dev/null | wc -l)
    if [ "$dirty" -eq 0 ]; then p git "working tree clean"
    else w git "추적 변경 $dirty개 (실행 전 확인 필요)"; fi
    git -C "$SWIFT_TREE" status --short 2>/dev/null | head -20
  else
    f git "Git 저장소 아님: $SWIFT_TREE"
  fi

  section 2 "YAML 경로"
  if [ -f "$YAML_FILE" ] && [ -r "$YAML_FILE" ]; then
    p yaml "읽기 가능: $(realpath "$YAML_FILE")"
  else
    f yaml "YAML 없음/읽기 불가: $YAML_FILE"
    echo; echo "치명 오류: YAML이 없어 나머지 검증을 중단한다."
    return 1
  fi

  section 3 "실행 디렉터리"
  if [ -d "$RUN_DIR" ]; then
    i rundir "pwd -P: $(cd "$RUN_DIR" && pwd -P)"
  else
    f rundir "실행 디렉터리 없음: $RUN_DIR"
  fi

  section 4 "YAML 키·경로 추출 및 해석"
  local YAML_DUMP=/tmp/t3_yaml_$$.txt
  rm -f "$YAML_DUMP" /tmp/t3_paths_$$.txt
  python3 - "$YAML_FILE" "$YAML_DUMP" <<'PYEOF'
import re,sys
src,out=sys.argv[1],sys.argv[2]
sec=None; rows=[]
for line in open(src,encoding="utf-8",errors="replace"):
    s=line.rstrip("\n")
    o=""; q=None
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
    ind=len(s)-len(s.lstrip(" "))
    t=s.strip()
    if ind==0 and t.endswith(":"):
        sec=t[:-1].strip(); continue
    if ind>0 and ":" in t:
        k,v=t.split(":",1); k=k.strip(); v=v.strip().strip("'\"")
        if sec: rows.append((sec,k,v))
with open(out,"w") as g:
    for sec,k,v in rows:
        g.write("%s\t%s\t%s\n"%(sec,k,v))
print("  YAML 전체 키 (Section:key = value)")
for sec,k,v in rows:
    print("  %-28s %-32s = %s"%(sec+":"+k,k,v))
PYEOF
  if [ ! -s "$YAML_DUMP" ]; then
    f yaml_parse "YAML에서 스칼라 키를 추출하지 못함"
  else
    p yaml_parse "스칼라 키 $(wc -l < "$YAML_DUMP")개 추출"
  fi

  local npaths=0
  while IFS=$'\t' read -r sec key val; do
    case "$key" in
      *file*|*path*)
        [ -z "$val" ] && continue
        npaths=$((npaths+1))
        local rp
        case "$val" in /*) rp=$(realpath -m "$val");; *) rp=$(realpath -m "$RUN_DIR/$val");; esac
        if [ -f "$rp" ] && [ -r "$rp" ]; then
          p path "$sec:$key -> $rp ($(stat -c%s "$rp") B)"
        elif [ -e "$rp" ]; then
          f path "$sec:$key -> $rp (파일 아님/읽기 불가)"
        else
          f path "$sec:$key -> $rp (없음)"
        fi
        echo "$sec:$key|$val|$rp" >> /tmp/t3_paths_$$.txt
        ;;
    esac
  done < "$YAML_DUMP"
  [ "$npaths" -eq 0 ] && w path "YAML에서 파일 경로 키를 찾지 못함"

  section 5 "입력 HDF5·MaterialID (소스 필수 필드 대조)"
  T3_TREE="$SWIFT_TREE" T3_RUN="$RUN_DIR" T3_YAML="$YAML_FILE" T3_DUMP="$YAML_DUMP" \
  T3_PY="$T3_PYTHON_RESOLVED" "$PY" - <<'PYEOF'
import os,sys,re
tree=os.environ["T3_TREE"]; run=os.environ["T3_RUN"]; dump=os.environ["T3_DUMP"]
kv={}
for line in open(dump):
    sec,k,v=line.rstrip("\n").split("\t",2); kv[sec+":"+k]=v
def g(k,d=""): return kv.get(k,d)
def emit(tag,area,msg): print("%s | %s | %s"%(tag,area,msg))
def rel(p):
    if os.path.isabs(p): return p
    return os.path.normpath(os.path.join(run,p))
hdf=rel(g("InitialConditions:file_name"))
if not hdf or not os.path.isfile(hdf):
    emit("FAIL","hdf5","입력 HDF5 없음: %s"%hdf); sys.exit(0)
try:
    import h5py, numpy as np
except Exception as e:
    emit("FAIL","hdf5","h5py/numpy 없음: %s"%e); sys.exit(0)
emit("PASS","hdf5","파일 존재: %s (%d B)"%(hdf,os.path.getsize(hdf)))
try:
    f=h5py.File(hdf,"r")
except Exception as e:
    emit("FAIL","hdf5","HDF5 열기 실패: %s"%e); sys.exit(0)
emit("INFO","hdf5","그룹: %s"%(", ".join(sorted(f.keys()))))
if "PartType0" not in f:
    emit("FAIL","hdf5","PartType0 그룹 없음"); sys.exit(0)
grp=f["PartType0"]
names=sorted(grp.keys())
emit("INFO","hdf5","PartType0 데이터셋: %s"%(", ".join(names)))
required=["Coordinates","Velocities","Masses","SmoothingLength","InternalEnergy","ParticleIDs","MaterialIDs"]
for k in required:
    if k in grp:
        d=grp[k]; emit("PASS","hdf5","필수 %s shape=%s dtype=%s"%(k,d.shape,d.dtype))
    else:
        emit("FAIL","hdf5","필수 데이터셋 누락: %s (SWIFT hydro/Planetary/hydro_io.h)"%k)
for k in ["Density","Entropies","SmoothingLengths","InternalEnergies","Densities"]:
    if k in grp: emit("INFO","hdf5","추가 데이터셋 %s shape=%s"%(k,grp[k].shape))
if "MaterialIDs" in grp:
    try:
        ids,counts=np.unique(grp["MaterialIDs"][:],return_counts=True)
        emit("INFO","materials","MaterialID 고유값: %s"%(", ".join("%d x %d"%(int(a),int(b)) for a,b in zip(ids,counts))))
        exp={400,402}
        extra=set(int(x) for x in ids)-exp
        if extra: emit("FAIL","materials","예상 밖 MaterialID: %s"%sorted(extra))
        else: emit("PASS","materials","MaterialID가 {400,402} 부분집합")
        if exp-set(int(x) for x in ids): emit("INFO","materials","HDF5에 없는 MaterialID: %s"%sorted(exp-set(int(x) for x in ids)))
    except Exception as e:
        emit("FAIL","materials","MaterialID 읽기 실패: %s"%e)
# EOS tables
sesp=os.path.join(tree,"src/equation_of_state/planetary/sesame.h")
sesraw=open(sesp,encoding="utf-8",errors="replace").read() if os.path.isfile(sesp) else ""
def exp_ver(name):
    if not sesraw: return None
    m=re.search(r'set_'+re.escape(name)+r'\s*\([^)]*\)\s*\{[^}]*?version_date\s*=\s*(\d+)',sesraw,re.S)
    return int(m.group(1)) if m else None
for sec,k,v in [l.rstrip("\n").split("\t",2) for l in open(dump)]:
    if k.endswith("_table_file") and v:
        path=rel(v)
        base=os.path.basename(path)
        if not (os.path.isfile(path) and os.access(path,os.R_OK)):
            emit("FAIL","eos","EOS 없음/읽기 불가: %s"%path); continue
        size=os.path.getsize(path)
        import hashlib
        h=hashlib.sha256()
        with open(path,"rb") as fh:
            for chunk in iter(lambda: fh.read(1<<20), b""): h.update(chunk)
        emit("INFO","eos","%s: %d B sha256=%s"%(path,size,h.hexdigest()))
        try:
            lines=open(path,encoding="utf-8",errors="replace").read().splitlines()
            name=k[len("planetary_"):-len("_table_file")] if k.startswith("planetary_") and k.endswith("_table_file") else k
            if len(lines)<12:
                emit("FAIL","eos","%s: 헤더 12행 부족 (실제 %d행)"%(base,len(lines))); continue
            toks="\n".join(lines[12:]).split()
            if len(toks)<3:
                emit("FAIL","eos","%s: version_date/num_rho/num_T 토큰 부족 (확보 %d개)"%(base,len(toks))); continue
            def as_int(t):
                try: return int(t)
                except Exception: return None
            ver=as_int(toks[0])
            if ver is None:
                emit("FAIL","eos","%s: version_date가 정수가 아님: %r"%(base,toks[0])); continue
            nr=as_int(toks[1]) if len(toks)>1 else None
            if nr is None:
                emit("FAIL","eos","%s: num_rho 누락/정수 아님 (version_date=%d, 토큰=%r)"%(base,ver,toks[1:3])); continue
            nt=as_int(toks[2]) if len(toks)>2 else None
            if nt is None:
                emit("FAIL","eos","%s: num_T 누락/정수 아님 (version_date=%d num_rho=%d, 토큰=%r)"%(base,ver,nr,toks[2:4])); continue
            if nr<=0 or nt<=0:
                emit("FAIL","eos","%s: 격자 크기가 0 또는 음수 (num_rho=%d num_T=%d, 양수 필요)"%(base,nr,nt)); continue
            need=3+nr+nt+4*nr*nt
            have=len(toks)
            if have<3+nr:
                emit("FAIL","eos","%s: 밀도 배열 부족 (필요 %d, 확보 %d)"%(base,nr,have-3)); continue
            if have<3+nr+nt:
                emit("FAIL","eos","%s: 온도 배열 부족 (필요 %d, 확보 %d)"%(base,nt,have-3-nr)); continue
            if have<need:
                emit("FAIL","eos","%s: 에너지·압력·음속·엔트로피 데이터 부족 (필요 %d, 확보 %d, 부족 %d)"%(base,need,have,need-have)); continue
            bad=None
            for i,t in enumerate(toks[:need]):
                try: float(t)
                except Exception: bad=(i,t); break
            if bad:
                emit("FAIL","eos","%s: 필수 데이터 영역에 숫자 아닌 토큰 (위치 %d: %r)"%(base,bad[0],bad[1])); continue
            ev=exp_ver(name)
            if ev is None:
                emit("INFO","eos","%s: 기대 version_date를 소스에서 확인 못함 (파일값 %d)"%(base,ver))
            elif ev==0:
                emit("INFO","eos","%s: 소스 기대 version_date=0(검사 생략), 파일값 %d"%(base,ver))
            elif ver!=ev:
                emit("FAIL","eos","%s: 버전 날짜 불일치: 파일 %d, 기대 %d"%(base,ver,ev)); continue
            extra=have-need
            emit("PASS","eos","%s: SESAME 토큰 구조 충족 (version_date=%d num_rho=%d num_T=%d 토큰=%d%s)"%(base,ver,nr,nt,have,", 추가 %d개 무시"%extra if extra>0 else ""))
        except Exception as e:
            emit("FAIL","eos","%s: 테이블 파싱 실패 %s"%(base,e))
# YAML EoS keys vs parser source
hdrp=os.path.join(tree,"src/equation_of_state/planetary/equation_of_state.h")
if not os.path.isfile(hdrp):
    emit("FAIL","eos_keys","소스 헤더 없음: %s"%hdrp)
else:
    hdr=open(hdrp,encoding="utf-8",errors="replace").read()
    keys=set(re.findall(r'"EoS:([A-Za-z0-9_]+)"',hdr))
    ykeys=[k.split(":",1)[1] for k in kv if k.startswith("EoS:")]
    if not ykeys: emit("FAIL","eos_keys","YAML에 EoS 섹션 없음")
    for k in sorted(ykeys):
        if k in keys:
            emit("PASS","eos_keys","EoS:%s — 파서 소스에서 인식"%k)
        else:
            emit("FAIL","eos_keys","EoS:%s — 파서 소스에서 미인식"%k)
    # enabled materials vs material id map
    factor=re.search(r'eos_planetary_type_factor\s+(\d+)',hdr)
    aneos=re.search(r'eos_planetary_type_ANEOS\s*=\s*(\d+)',hdr)
    def mid(name):
        m=re.search(r'eos_planetary_id_'+name+r'\s*=\s*eos_planetary_type_ANEOS\s*\*\s*eos_planetary_type_factor(?:\s*\+\s*(\d+))?',hdr)
        return int(aneos.group(1))*int(factor.group(1))+int(m.group(1) or 0)
    mapping={400:"ANEOS_forsterite",402:"ANEOS_Fe85Si15"}
    try:
        calc={mid("ANEOS_forsterite"):"ANEOS_forsterite",mid("ANEOS_Fe85Si15"):"ANEOS_Fe85Si15"}
        if calc==mapping: emit("PASS","materials","소스 enum: 400=forsterite, 402=Fe85Si15")
        else: emit("FAIL","materials","소스 enum 계산 불일치: %s"%calc)
    except Exception as e:
        emit("FAIL","materials","MaterialID enum 계산 실패: %s"%e)
    for midv,name in mapping.items():
        on=g("EoS:planetary_use_"+name,"")
        if on=="1": emit("PASS","eos_keys","EoS:planetary_use_%s=1 (ID %d)"%(name,midv))
        else: emit("FAIL","eos_keys","EoS:planetary_use_%s=%r (1이어야 함, ID %d)"%(name,on,midv))
# fixed entropy / time settings
ent=[k for k in kv if "entropy" in k.lower()]
emit("INFO" if not ent else "WARN","yaml","fixed-entropy 관련 YAML 키: %s"%(ent or "없음"))
def want(k,v):
    got=g(k,"")
    if got==v: emit("PASS","yaml","%s = %s"%(k,v))
    else: emit("FAIL","yaml","%s = %r (기록 기대값 %s)"%(k,got,v))
want("TimeIntegration:time_end","54000")
want("Snapshots:basename","demo_impact_n50")
want("Snapshots:time_first","0")
want("Snapshots:delta_time","2000")
want("Snapshots:subdir","snapshots")
emit("INFO","yaml","Statistics:delta_time = %s"%g("Statistics:delta_time","(미지정)"))
try:
    te=float(g("TimeIntegration:time_end")); tf=float(g("Snapshots:time_first")); dt=float(g("Snapshots:delta_time"))
    if dt>0: emit("INFO","yaml","예상 스냅샷 수: %d (t=%g..%g, dt=%g)"%(int((te-tf)//dt)+1,tf,te,dt))
except Exception: pass
PYEOF

  section 6 "Impact 바이너리"
  i python "HDF5 검사 Python: $PY"
  if [ -f "$SWIFT_BIN" ]; then
    p bin "존재: $SWIFT_BIN ($(stat -c%s "$SWIFT_BIN") B, $(stat -c%y "$SWIFT_BIN"))"
    [ -x "$SWIFT_BIN" ] && p bin "실행 권한 있음" || f bin "실행 권한 없음"
    i bin "SHA-256: $(sha256sum "$SWIFT_BIN" | awk '{print $1}')"
    i bin "file: $(file -b "$SWIFT_BIN" 2>/dev/null | cut -c1-120)"
    i bin "version strings: $(strings -a "$SWIFT_BIN" 2>/dev/null | grep -m1 -E 'SWIFT|swift' | cut -c1-100)"
  else
    f bin "바이너리 없음: $SWIFT_BIN"
  fi

  section 7 "빌드 플래그 (config.h·바이너리)"
  local cfgs=""
  for c in "$SWIFT_TREE/config.h" "$SWIFT_TREE/build/config.h"; do [ -f "$c" ] && cfgs="$cfgs $c"; done
  if [ -n "$cfgs" ]; then
    for c in $cfgs; do
      if grep -qE '^#define[[:space:]]+EOS_PLANETARY[[:space:]]+1' "$c"; then p build "$c: EOS_PLANETARY=1"
      else f build "$c: EOS_PLANETARY 정의 없음"; fi
      if grep -qE '^#define[[:space:]]+PLANETARY_FIXED_ENTROPY' "$c"; then f build "$c: PLANETARY_FIXED_ENTROPY 정의됨(impact에는 비활성이어야 함)"
      else p build "$c: PLANETARY_FIXED_ENTROPY 미정의(비활성)"; fi
    done
  else
    w build "config.h 없음 — 바이너리 문자열로 대체 확인"
  fi
  if [ -f "$SWIFT_BIN" ]; then
    if strings -a "$SWIFT_BIN" 2>/dev/null | grep -qF "EoS:planetary_use_ANEOS_forsterite"; then
      p build "바이너리에 ANEOS forsterite EoS 문자열 존재(행성 EOS 컴파일 근거)"
    else
      f build "바이너리에 ANEOS forsterite EoS 문자열 없음"
    fi
  fi

  section 8 "출력 경로·쓰기 권한"
  local sub base
  sub=$(yaml_get Snapshots subdir); base=$(yaml_get Snapshots basename)
  [ -z "$sub" ] && sub="."
  check_writable "$RUN_DIR/$sub" "snapshots"
  i out "스냅샷 예상: $RUN_DIR/$sub/${base}_0000.hdf5 (basename=$base)"
  check_writable "$RUN_DIR/statistics.txt" "statistics"
  i out "통계 예상: $RUN_DIR/statistics.txt (Statistics:energy_file_name 기본값+ .txt)"
  local ren; ren=$(yaml_get Restarts enable)
  if [ "$ren" = "1" ]; then
    check_writable "$RUN_DIR/restart" "restart"
    i out "restart 예상: $RUN_DIR/restart/swift_000000.rst"
  else
    i out "Restarts:enable=${ren:-미지정} → restart 출력 없음 예상"
  fi
  if [ -f /tmp/t3_paths_$$.txt ]; then rm -f /tmp/t3_paths_$$.txt; fi
  rm -f "$YAML_DUMP"

  return 0
}

OUT=/tmp/t3_out_$$.txt
main > "$OUT" 2>&1
cat "$OUT"
P=$(grep -c '^PASS' "$OUT"); F=$(grep -c '^FAIL' "$OUT")
W=$(grep -c '^WARN' "$OUT"); I=$(grep -c '^INFO' "$OUT")
cp "$OUT" "$LOG"; rm -f "$OUT"
echo; echo "==== 요약"
echo "PASS=$P FAIL=$F WARN=$W INFO=$I"
echo "로그: $LOG"
echo "끝: $(date -Iseconds)"
if [ "$F" -gt 0 ]; then echo "결과: FAIL 항목이 있어 실행 준비 미완료"; exit 1; fi
echo "결과: 사전검증 통과 (FAIL 없음)"; exit 0
