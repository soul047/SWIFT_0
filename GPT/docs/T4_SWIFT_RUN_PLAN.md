# T4 SWIFT 충돌 계산 실행 계획

- 작성: Manus
- 작성일: 2026-12-02
- 상태: **실행 승인 완료(포그라운드). 첫 실행은 `-f` 오류, 두 번째는 모드 플래그 누락으로 즉시 종료. 세 번째 실행 대기.**
- 전제: `DemoImpactRun3/t4_impact_r99.yml`을 플래그 반영판으로 재생성해야 한다(새 SHA-256 `cea49271...`, 2,229 B). 결합 HDF5 SHA-256 `af570fdf...` 불변.

## 1. 승인 대상

```bash
cd /home/soulm/SWIFT/examples/Planetary/DemoImpactRun3
/home/soulm/SWIFT/swift --hydro --self-gravity --threads=8 t4_impact_r99.yml
```

작업 디렉터리는 반드시 `DemoImpactRun3`이다. YAML의 `snapshots`, `statistics.txt`는 상대경로이고, EOS `../EoSTables/`도 이 디렉터리 기준으로 해석된다.

## 2. 실행 스크립트

- 경로: `GPT/scripts/t4_run_swift.sh`
- 모드: `--background`(기본), `--foreground`, `--status`(읽기 전용)

시작 모드는 다음을 확인한 뒤에만 `swift`를 실행한다.

| 확인 | 기준 |
|---|---|
| YAML SHA-256 | `5f8a8d4edd2a2d9d51ddccf0d0878c4029cefcff1fd2b918bc151424b74b9581` |
| 결합 HDF5 SHA-256 | `af570fdfad9d41cfe698ffd48221209d5ea9a62dd24c922ff3b9ed363f99ef28` |
| snapshots/ | 파일 0개 |
| restart/ | 파일 0개 |
| statistics.txt, swift_run.log, swift_run.pid | 없음 |
| 디스크 여유 | 5 GB 초과 |
| swift | 실행 권한 있음. 크기·SHA-256을 로그에 기록 |

시작 후 결합 HDF5와 YAML의 SHA-256이 그대로인지 다시 확인한다. 다르면 FAIL로 멈춘다.

## 3. 백그라운드 실행 방식

```text
setsid bash -c '/home/soulm/SWIFT/swift --hydro --self-gravity --threads=8 t4_impact_r99.yml; rc=$?; echo "SWIFT_EXIT=$rc" >> swift_run.log' \
  > swift_run.log 2>&1 < /dev/null &
```

- `setsid`로 새 세션을 만들어 터미널을 닫아도 계속 실행된다.
- PID는 `swift_run.pid`에 저장되고, 그 PID가 프로세스 그룹 ID다.
- 종료 코드는 로그 마지막 `SWIFT_EXIT=`에 남는다.
- 로그: `DemoImpactRun3/swift_run.log`

## 4. 예상 소요와 자원

정확한 예측 근거는 아직 없다. T10 settling은 10,000 s를 계산했고, 이번 T4는 86,400 s로 8.64배 길다. 입자 수도 118,327개로 같다. 수 시간에서 하루 이상 걸릴 수 있다고 보는 것이 안전하다.

디스크 예상:

- 스냅샷 25개(0, 3600, ..., 86400 s). t=0 크기는 5.59 MB, 이후 조금씩 증가.
- restart 1시간 간격, 각 약 40 MB. 최대 약 1 GB.
- statistics.txt는 145행(600 s 간격).

여유 공간은 973 GB 수준이므로 디스크는 병목이 아니다.

## 5. 상태 확인

```bash
bash /tmp/t4_run_swift.sh --status
```

출력 항목: PID 생존, 프로세스 그룹, 스냅샷·restart 파일 수, statistics 마지막 2행, 로그 마지막 5줄, `SWIFT_EXIT=`.

## 6. 중단과 재개

중단:

```bash
kill -- -$(cat /home/soulm/SWIFT/examples/Planetary/DemoImpactRun3/swift_run.pid)
```

1시간마다 restart 파일이 있으므로 재개는 가능하지만, SWIFT의 restart 실행 인자를 실제 바이너리 도움말로 확인한 뒤 별도 명령을 제시한다. 지금은 재개 명령을 약속하지 않는다.

## 7. 실행 후 검증 계획

1. 로그의 `SWIFT_EXIT=` 값.
2. 스냅샷 개수와 이름, 각 파일 SHA-256·크기.
3. `statistics.txt` 행 수, 마지막 t와 E_tot.
4. restart 파일 개수·크기.
5. YAML·결합 HDF5·swift 바이너리 SHA-256 불변.
6. NaN/Inf, 입자 수 변화, 총질량 변화.
7. 첫 스냅샷(t=0)과 마지막 스냅샷의 에너지·운동량.

검증은 별도 읽기 전용 스크립트로 수행하고, 결과를 `T4.md`, `EXECUTION_LOG.md`, `PROJECT_STATUS.md`에 기록한다.

## 8. 위험과 반대 의견

- **물리적 불안정**: 접촉 후 입자가 튀거나 dt가 급감하면 계산이 매우 느려질 수 있다. statistics와 로그로 조기 판단한다. 1시간 restart가 있으므로 중단·재개가 가능하다.
- **Windows 절전**: WSL2는 Windows가 절전/종료되면 멈춘다. 실행 중 절전을 끄는 편이 좋다.
- **시간 예측 불가**: 실제 소요 시간을 모른 채 시작하는 것이 부담이면, `time_end`를 54000 s로 줄인 YAML을 새로 만드는 대안이 있다. 원본 YAML은 덮어쓰지 않는다.
- **백그라운드 실패 감지 지연**: 로그를 주기적으로 확인하지 않으면 실패를 늦게 알 수 있다. `--status`를 하루 몇 번 실행하는 것을 권한다.

## 9. 승인 후 절차

1. 사용자가 백그라운드 실행을 승인한다.
2. Manus가 고정 커밋 URL과 SHA-256이 포함된 단일 명령을 제공한다.
3. 사용자가 WSL에서 실행하고 출력(PID, PASS 수, STATUS)을 제출한다.
4. Manus가 결과를 기록하고, `--status` 확인 시점을 안내한다.
5. 계산 종료 후 7절 검증을 별도 단계로 진행한다.

## 10. 2026-12-02 15:56 첫 실행 실패와 수정 (E-057)

첫 실행은 `SWIFT_EXIT=1`, 로그 마지막 `Error: no parameter file was supplied.`로 즉시 끝났다. 원인은 `-f`다. SWIFT 2026.04에서 `-f`는 `--cpu-frequency`이고 파라미터 파일은 위치 인자다.

```text
Usage: swift [options] param-file
    -f, --cpu-frequency=<str>   Overwrite the CPU frequency (Hz)
```

수정 후 명령은 `swift -t 8 t4_impact_r99.yml`이다. YAML 머리말도 같은 오류를 갖고 있었으므로 재생성한다. 실패 로그와 기존 YAML은 삭제하지 않고 이름을 바꿔 보존한다.

## 11. 2026-12-02 16:03 두 번째 실행 실패와 수정 (E-059)

두 번째 실행은 `Error: At least one of --hydro, --external-gravity or --self-gravity must be chosen.`으로 즉시 끝났다. SWIFT 2026.04는 실행 모드 플래그가 필요하다. T10 settling에서 성공한 명령과 같은 `--hydro --self-gravity --threads=8`을 붙인다.

```text
/home/soulm/SWIFT/swift --hydro --self-gravity --threads=8 t4_impact_r99.yml
```

YAML 머리말도 같은 명령으로 바꾸므로 재생성한다. 기존 YAML과 실패 로그는 이름을 바꿔 보존한다.
