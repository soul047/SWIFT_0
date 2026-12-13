# T13 저장소 1단계 기준선 — 실제 사용자 PC 보고

작성: 2026-12-13 (KST)  
상태: **READONLY_BASELINE_RECORDED. 쓰기 시험 미실행. T13 OPEN.**  
관련: T13 Issue #13, `T13_STORAGE_READONLY_STAGE1.md`, `T13_T14_OPERATIONAL_CUTOVER_PLAN.md`

## 1. 결론

사용자가 실제 Windows/WSL 환경에서 읽기 전용으로 확인한 저장소 기준선을 기록했다. C:와 D:는 **서로 다른 물리 디스크**로 판정됐다. C:는 Disk 1의 SATA SSD(TS512GSSD370S, NTFS, 475.347 GiB), D:는 Disk 0의 SATA HDD(WDC WD10EZEX-22MFCA0, NTFS, 931.496 GiB)다. D:의 `/mnt/d`는 FSTYPE `9p`, `rw,noatime,...` 옵션으로 mount되어 있다. `D:\SWIFT_DATA`는 존재하며 파일 0개, `du` 0이다.

WSL ext4는 `/dev/sdd`, target `/`, FSTYPE `ext4`로 확인됐다. guest 파일시스템은 1007G 중 6.4G를 사용하고 950G가 여유이며, 사용률은 1%다. 이 950G는 **WSL guest의 가상 여유 공간**이고, Windows C:의 실제 여유 73.200 GiB와는 다른 값이다.

따라서 **D:는 렌더링·대용량 임시 데이터용 data plane 후보**이고, WSL ext4는 control plane 후보로 유지한다. 다만 `flock`/rename/fsync/symlink/대소문자/성능 시험은 아직 실행하지 않았으므로 D:를 control plane으로 승격하지 않는다. 운영 Registry/RUNS_ROOT도 만들지 않는다.

## 2. Windows 기준선 표

| 항목 | C: | D: |
|---|---|---|
| Drive letter | C: | D: |
| Disk Number | 1 | 0 |
| Model | TS512GSSD370S | WDC WD10EZEX-22MFCA0 |
| Media / Bus | SATA SSD | SATA HDD |
| Partition style | GPT | GPT |
| Health / Operational | Healthy / Online | Healthy / Online |
| Filesystem | NTFS | NTFS |
| Volume bytes | 510,399,922,176 | 1,000,186,310,656 |
| Volume GiB | 475.347 | 931.496 |
| Free bytes | 78,598,094,848 | 982,221,049,856 |
| Free GiB | 73.200 | 914.765 |
| Free percent | 15.399% | 98.204% |
| Used bytes | 431,801,827,328 | 17,965,260,800 |
| Used GiB | 402.147 | 16.731 |

물리 관계 판정: **`C_D_DIFFERENT_PHYSICAL_DISK`**. 근거는 Disk Number 1/0 차이, SSD/HDD 모델 차이, 볼륨 크기 차이다. DiskNumber는 하드웨어 변경 후 달라질 수 있으므로 모델·크기를 교차 근거로 사용했다. 별도의 `Get-PhysicalDisk` 출력은 이번 보고에 포함되지 않았다.

## 3. WSL ext4와 `/mnt/d`

| 항목 | WSL ext4 | D: DrvFs |
|---|---|---|
| TARGET | `/` | `/mnt/d` |
| SOURCE | `/dev/sdd` | `D:\` |
| FSTYPE | `ext4` | `9p` |
| OPTIONS | `rw,relatime,discard,errors=remount-ro,data=ordered` | `rw,noatime,aname=drvfs;path=D:\;uid=1000;gid=1000;symlinkroot=/mnt/,cache=0x` |
| Size | 1007G | 932G |
| Used | 6.4G | 17G |
| Available | 950G | 915G |
| Use% | 1% | 2% |

WSL ext4의 950G는 **guest 파일시스템 여유 공간**이다. 실제 Windows host 저장소 여유는 C: 78,598,094,848 bytes(73.200 GiB), D: 982,221,049,856 bytes(914.765 GiB)다. 스크립트의 기본 최대 사용량 96 MiB는 이 host 여유에 비해 작지만, 실제 용량 제한은 Windows host 저장소를 기준으로 판단하고, 쓰기 전에 host 여유를 별도로 확인한다.

`/mnt/d`가 `9p`로 표시된 것은 WSL의 DrvFs 접근이 9p 계층을 통해 노출된다는 뜻이다. 이는 Windows NTFS의 POSIX 의미론을 그대로 보장하지 않는다. `flock`, atomic rename, directory fsync, symlink, hardlink, mode bits, case sensitivity는 별도 시험으로 확인해야 한다.

`D:\SWIFT_DATA` 인벤토리:

| 항목 | 값 |
|---|---|
| 존재 | 예 |
| 내부 파일 수 | 0 |
| `du` 결과 | 0 |
| `df` 결과 | 932G 전체, 17G 사용, 915G 여유, 2% |

## 4. 확인된 것과 확인되지 않은 것

확인된 것:

- C:와 D:의 DiskNumber, 모델, media, filesystem, volume/free bytes.
- C:와 D:가 서로 다른 물리 디스크라는 판정.
- `/mnt/d` mount target/source/FSTYPE/options.
- WSL ext4 target `/`, source `/dev/sdd`, FSTYPE `ext4`, mount options, `df` 1007G/6.4G/950G/1%.
- `D:\SWIFT_DATA` 존재, 파일 0개, `du` 0, `df` 여유 915G.
- D:가 현재 비어 있어 기존 데이터 손실 위험이 낮다는 점.

확인되지 않은 것:

- WSL ext4의 `lsblk`/block device 구성.
- D: DrvFs에서의 `O_EXCL`, atomic rename, overwrite protection, `flock`/`lockf`, file/directory fsync, symlink/hardlink, permission, case sensitivity.
- WSL ext4와 D:의 순차 I/O 성능 비교.
- 실제 전원 손실 시 durability. fsync 성공만으로 입증되지 않는다.
- SQLite backup API snapshot과 restore-to-scratch.
- Google Drive 업로드·재다운로드·SHA-256 비교.
- `Get-PhysicalDisk` 교차 출력.

## 5. 사용자 결정

- 추가 SSD 및 NAS 구매는 보류한다.
- 기존 C:의 WSL ext4 계산 환경은 유지한다.
- D:는 렌더링·대용량 작업용으로 사용한다.
- 기존 Google Cloud 저장 공간을 독립 백업 후보로 채택한다.
- 실제 백업·복원 검증 전에는 “백업 완료”로 판정하지 않는다.

## 6. 판정과 다음 단계

| 항목 | 판정 |
|---|---|
| C:/D: 물리 독립성 | **DIFFERENT_PHYSICAL_DISK** |
| D: filesystem/mount 기록 | **RECORDED** |
| WSL ext4 filesystem/mount 기록 | **RECORDED** |
| WSL ext4 950G와 Windows host free 구분 | **RECORDED** |
| D: data plane 후보 | **QUALIFIED_WITH_LIMITS** |
| D: control plane | **NOT_ALLOWED** |
| 파일시스템 의미론 쓰기 시험 | **NOT_RUN — separate approval required** |
| SQLite backup/restore | **PLANNED_ONLY** |
| Google Drive backup | **CANDIDATE_ONLY** |
| T13 1단계 | **READONLY_BASELINE_RECORDED** |
| T13 상태 | **OPEN** |

다음 단계는 `GPT/docs/T13_FS_SEMANTICS_TEST_DESIGN.md`의 격리 시험을 사용자 승인 후 실행하는 것이다. 먼저 ext4에서 스크립트를 검증하고, 그 다음 D: DrvFs에서 같은 시험을 수행한다. 쓰기 시험은 `T13_SCRATCH` 아래의 고유 디렉터리에서만 수행하며, 기존 RUN_DIR·HDF5·Restart·YAML·Registry/RUNS_ROOT에는 접근하지 않는다.

## 7. 무결성

기계 판독 기준선은 `T13_STORAGE_BASELINE.json`이다. 이 디렉터리의 `SHA256SUMS`는 README, 기준선 JSON, sandbox 스크립트 검증 JSON을 검증한다. 이 증거에는 원본 SQLite, token, PID, boot ID, 사용자 절대경로를 넣지 않았다.

## 8. 준비된 시험과 계획

- `GPT/scripts/t13/t13_fs_semantics.py`: 16개 격리 시험. Manus sandbox ext4에서 14 PASS + 2 OBSERVED, FAIL 0, ERROR 0으로 스크립트만 검증했다. 실제 scratch 사용량은 85,988,632 bytes였고, safety guard 9종이 PASS했다. 스크립트 SHA-256은 `f3ea43be8fa3f5a8059f06b26663b6df19b7a248dd2cf2626510e408d86aff1e`다.
- `GPT/docs/T13_FS_SEMANTICS_TEST_DESIGN.md`: 예상 결과, 중단 조건, 최대 사용량, 승인 경계.
- `GPT/docs/T13_SQLITE_BACKUP_RESTORE_PLAN.md`: SQLite backup API와 restore-to-scratch 계획.
- `GPT/docs/T13_GOOGLE_DRIVE_BACKUP_DESIGN.md`: Google Drive 독립 백업 후보 설계.

Sandbox 검증 결과는 `SANDBOX_SCRIPT_VALIDATION.json`에 분리했다. 이는 사용자 WSL ext4 또는 D: DrvFs 측정이 아니며, 실제 쓰기 시험은 별도 승인 전 금지한다.
