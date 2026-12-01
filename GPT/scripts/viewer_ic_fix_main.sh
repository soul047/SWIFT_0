#!/usr/bin/env bash
################################################################################
# universe_simulator IC 뷰어 수정: __main__ 가드를 모든 라우트 뒤로 이동
#
# 배경: viewer_ic_extension.sh가 공백 없는 가드 `if __name__=='__main__':`를
#       인식하지 못해 신규 라우트를 app.run() 뒤에 삽입했다. 그 결과
#       `python app.py`로 시작하면 /ic가 404가 된다.
#
# 동작:
#   1. app.py 백업 (덮어쓰기 금지, 타임스탬프)
#   2. 가드를 공백·따옴표 형태와 무관하게 찾아 파일 끝으로 이동
#   3. py_compile, import 검증 (실패 시 자동 복구)
#   4. 서버 재기동 후 /, /health, /ic, /api/ic/list, 입자 API 2종 HTTP 200 검증
#
# 실행: bash viewer_ic_fix_main.sh
# 되돌리기: cp app.py.bak_ICVIEWERFIX_<시각> app.py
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

BAK="$APP.bak_ICVIEWERFIX_$STAMP"
cp -n "$APP" "$BAK" || { echo "FAIL: 백업 실패"; exit 2; }
echo "백업: $BAK"

"$PY" - "$APP" <<'PYEOF'
import re
import sys

path = sys.argv[1]
src = open(path, encoding="utf-8").read()
lines = src.splitlines(keepends=True)
pat = re.compile(r"^(\s*)if\s+__name__\s*==\s*['\"]__main__['\"]\s*:\s*$")

gi = None
for i, line in enumerate(lines):
    if pat.match(line.rstrip("\n")):
        gi = i
        break

if gi is None:
    print("NO_GUARD: __main__ 블록이 없어 변경하지 않는다.")
    sys.exit(0)

indent = len(lines[gi]) - len(lines[gi].lstrip())
j = gi + 1
while j < len(lines):
    s = lines[j]
    if s.strip() == "":
        j += 1
        continue
    if len(s) - len(s.lstrip()) <= indent:
        break
    j += 1

if all(not l.strip() for l in lines[j:]):
    print("ALREADY_LAST: 가드가 이미 파일 끝에 있다. 변경 없음.")
    sys.exit(0)

block = lines[gi:j]
rest = lines[:gi] + lines[j:]
while rest and rest[-1].strip() == "":
    rest.pop()

new = "".join(rest) + "\n\n" + "".join(block).rstrip("\n") + "\n"
open(path, "w", encoding="utf-8").write(new)
print("MOVED: 가드 %d행을 파일 끝으로 이동 (블록 %d줄)" % (gi + 1, len(block)))
PYEOF

"$PY" -m py_compile "$APP" || { cp "$BAK" "$APP"; echo "FAIL: py_compile 실패. 백업으로 복구: $BAK"; exit 1; }
cd "$VIEWER_DIR" && "$PY" -c "import app; print('IMPORT OK, routes:', len(app.app.url_map._rules))" || { cp "$BAK" "$APP"; echo "FAIL: import 실패. 백업으로 복구: $BAK"; exit 1; }

# --- 서버 재기동 ---
if [ -f "$PIDFILE" ]; then
    kill "$(cat "$PIDFILE")" 2>/dev/null
fi
command -v fuser >/dev/null 2>&1 && fuser -k "${PORT}/tcp" 2>/dev/null
sleep 1
cd "$VIEWER_DIR" || exit 1
nohup "$PY" app.py > "$LOG" 2>&1 &
echo $! > "$PIDFILE"
sleep 3

# --- HTTP 검증 ---
NFAIL=0
for u in / /health /ic /api/ic/list /api/ic/particles/target /api/ic/particles/impactor; do
    code=$(curl -s -m 20 -o /dev/null -w "%{http_code}" "http://127.0.0.1:${PORT}${u}")
    if [ "$code" = "200" ]; then
        echo "PASS | HTTP $code | $u"
    else
        echo "FAIL | HTTP $code | $u"
        NFAIL=$((NFAIL+1))
    fi
done

echo
echo "==== /api/ic/list 응답 미리보기"
curl -s -m 20 "http://127.0.0.1:${PORT}/api/ic/list" | head -c 400
echo
echo "==== 요약"
if [ "$NFAIL" -ne 0 ]; then
    echo "FAIL=${NFAIL}. 서버 로그: $LOG"
    exit 1
fi
echo "모든 라우트 HTTP 200. 브라우저에서 http://127.0.0.1:${PORT}/ic 를 확인하세요."
echo "되돌리기: cp $BAK $APP"
exit 0
