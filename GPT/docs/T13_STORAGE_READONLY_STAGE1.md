# T13 저장소 1단계 — 읽기 전용 하드웨어·저장소 조사

작성: 2026-12-13 (KST)  
상태: **READONLY_BASELINE_RECORDED. C:/D: 물리 관계, `/mnt/d` mount, WSL ext4 `/dev/sdd` 950 GiB 여유가 기록됐다. 쓰기 의미론 시험은 미실행이다.**  
관련: T13 Issue #13, `T13_T14_OPERATIONAL_CUTOVER_PLAN.md`, `DATA_LIFECYCLE_POLICY.md`

## 0. 2026-12-13 실행 결과

사용자가 실제 Windows/WSL에서 읽기 전용으로 확인한 결과를 `GPT/evidence/T13_2026-12-13/`에 기록했다. Manus가 사용자 PC에서 명령을 실행한 것은 아니다.

| 항목 | 결과 |
|---|---|
| C: | Disk 1, TS512GSSD370S, SATA SSD, NTFS, 475.347 GiB |
| D: | Disk 0, WDC WD10EZEX-22MFCA0, SATA HDD, NTFS, 931.496 GiB |
| C:/D: 물리 관계 | **`C_D_DIFFERENT_PHYSICAL_DISK`** |
| `/mnt/d` | FSTYPE `9p`, `rw,noatime,...` |
| `D:\SWIFT_DATA` | 존재, 파일 0개, `du` 0, `df` 932G/17G/915G/2% |
| WSL ext4 | `/dev/sdd`, target `/`, FSTYPE `ext4`, 1007G/6.4G/950G/1% |
| 쓰기 의미론 시험 | **NOT_RUN — 별도 승인 필요** |
| 1단계 판정 | **`READONLY_BASELINE_RECORDED`** |

WSL ext4는 `/dev/sdd`의 `ext4`이고 target은 `/`이며, guest 기준 1007G 중 6.4G를 사용하고 950G가 여유다. 이 950G는 **guest 가상 여유 공간**이며, Windows host의 실제 여유 C: 73.200 GiB, D: 914.765 GiB와 구분한다. 실제 용량 제한은 Windows host 저장소를 기준으로 판단한다.

## 1. 목적과 경계

T13 1단계의 목적은 운영 전환이 아니라 **현재 PC의 저장 구조를 읽기 전용으로 정확히 기록하는 것**이다. Windows 물리 디스크, C:/D: 볼륨, WSL ext4, `/mnt/d` mount semantics, 여유 공간을 확인한다. 이 기록이 있어야 D:를 data plane으로 쓸 수 있는지, 독립 백업 후보가 무엇인지, T13 2단계 이후의 쓰기·성능 시험을 어디서 할지 결정할 수 있다.

이 단계에서 하지 않는 것:

- 파일 생성·수정·이동·삭제·압축
- 디스크 포맷, 파티션 변경, mount 변경, `fsck`, `mkfs`
- WSL 배포판 재설치·이전, VHDX 이동·축소·압축
- 운영 Registry/RUNS_ROOT/Host Profile 생성
- 실제 SWIFT 계산, Flask 재시작, 실제 Supabase 변경
- 기존 T4-1/T4-2 HDF5, YAML, 로그, Restart, RUN_DIR 접근·변경
- `D:\SWIFT_DATA`에 임의 파일 생성

모든 명령은 **읽기 전용**이다. 출력은 채팅에 복사해서 전달한다. 출력 파일을 새로 만들지 않는다. 명령이 오류를 내면 다음 단계로 넘어가지 말고 오류 문장과 함께 중단한다.

## 2. 진행 원칙

한 번에 한 명령만 실행한다. 각 단계는 “명령 → 출력 확인 → 다음 단계” 순서다. 아래의 명령을 한꺼번에 붙여 넣지 않는다. 첫 번째 명령은 Windows PowerShell을 WSL에서 호출하는 형태다. 이미 WSL 터미널에 있다면 그대로 실행할 수 있다. PowerShell 창을 따로 열어도 같은 명령을 `powershell.exe` 없이 실행할 수 있다.

## 3. 1단계 — Windows 물리 디스크

### T13-S1-01. 디스크 목록

```bash
powershell.exe -NoProfile -Command "Get-Disk | Select-Object Number,FriendlyName,SerialNumber,Size,PartitionStyle,BusType,HealthStatus,OperationalStatus | Format-Table -AutoSize"
```

기록할 값:

- Disk Number
- FriendlyName, SerialNumber
- Size, BusType, HealthStatus
- C:와 D:가 나중에 어느 Disk Number에 속하는지

정상이라면 디스크가 1개 이상 표시된다. `Get-Disk`가 인식되지 않거나 접근 거부가 나오면 중단하고 오류를 전달한다.

### T13-S1-02. C:/D: 파티션과 Disk Number

```bash
powershell.exe -NoProfile -Command "Get-Partition | Where-Object { \$_.DriveLetter -in 'C','D' } | Select-Object DiskNumber,PartitionNumber,DriveLetter,Size,Type | Format-Table -AutoSize"
```

기록할 값:

- C:의 DiskNumber
- D:의 DiskNumber
- 각 파티션 크기와 Type

판정:

| 관찰 | 판정 | 의미 |
|---|---|---|
| C:와 D:의 DiskNumber가 같음 | `C_D_SAME_PHYSICAL_DISK` | D:는 같은 물리 디스크의 볼륨이다. D: 폴더는 독립 백업이 될 수 없다. |
| C:와 D:의 DiskNumber가 다름 | `C_D_DIFFERENT_PHYSICAL_DISK` | 물리적으로 다른 디스크다. 그래도 D:는 data plane이며, 독립 백업은 별도 매체로 검증해야 한다. |
| C: 또는 D:가 없음 | `VOLUME_MISSING` | 중단하고 드라이브 문자·마운트 상태를 먼저 확인한다. |

### T13-S1-03. 볼륨 파일시스템과 여유 공간

```bash
powershell.exe -NoProfile -Command "Get-Volume | Where-Object { \$_.DriveLetter -in 'C','D' } | Select-Object DriveLetter,FileSystemLabel,FileSystem,DriveType,HealthStatus,Size,SizeRemaining | Format-Table -AutoSize"
```

기록할 값:

- C:와 D:의 FileSystem (예: NTFS, exFAT)
- Size, SizeRemaining
- HealthStatus

D:가 NTFS가 아니면 파일 권한·symlink·대소문자·fsync 의미가 WSL ext4와 더 멀어진다. exFAT/FAT32는 data plane 후보로만 기록하고, scientific raw의 유일한 사본으로 쓰지 않는다.

### T13-S1-04. 물리 디스크 모델과 인터페이스

```bash
powershell.exe -NoProfile -Command "Get-PhysicalDisk | Select-Object DeviceId,FriendlyName,SerialNumber,MediaType,BusType,Size,HealthStatus,OperationalStatus | Format-Table -AutoSize"
```

기록할 값:

- 실제 물리 디스크 모델·SerialNumber
- SSD/HDD, BusType (NVMe/SATA/USB)
- C:와 D:가 같은 장치인지 교차 확인

`Get-PhysicalDisk`가 권한 문제로 실패하면 `Get-Disk`/`Get-Partition` 결과만으로 1단계를 마치고, 실패 문장을 기록한다. 추측으로 “독립”이라고 판정하지 않는다.

### T13-S1-05. WSL VHDX 위치와 크기

```bash
powershell.exe -NoProfile -Command "Get-ChildItem \"\$env:LOCALAPPDATA\wsl\" -Recurse -Filter *.vhdx -ErrorAction SilentlyContinue | Select-Object FullName,Length,CreationTime,LastWriteTime | Format-List"
```

기록할 값:

- VHDX가 C:에 있는지
- VHDX 파일 크기
- 생성·수정 시각

VHDX가 C:에 있으면 WSL ext4의 실제 물리 기반은 C: 디스크다. D:가 다른 DiskNumber라면 WSL ext4와 D:는 물리적으로 분리될 수 있다. 같은 DiskNumber라면 분리되지 않는다.

## 4. 2단계 — WSL ext4

### T13-S1-06. WSL ext4 mount와 파일시스템

```bash
findmnt -T "$HOME" -o TARGET,SOURCE,FSTYPE,OPTIONS
```

기록할 값:

- TARGET, SOURCE
- FSTYPE이 `ext4`인지
- OPTIONS에 `rw`, `relatime` 등이 어떻게 표시되는지

`FSTYPE`이 `ext4`가 아니면 WSL 제어 계층의 전제가 깨진다. 중단하고 그대로 보고한다.

### T13-S1-07. WSL ext4 여유 공간

```bash
df -hT "$HOME"
```

기록할 값:

- Size, Used, Avail, Use%
- Avail이 T8 설계 최소 기준 **5 GiB** 이상인지

5 GiB 미만이면 `INSUFFICIENT_EXT4_HEADROOM`으로 기록하고, 2단계 이후의 쓰기·benchmark를 시작하지 않는다. 5 GiB 이상이어도 실제 시험 전 최소 10 GiB 여유를 권장한다.

### T13-S1-08. WSL 블록 장치

```bash
lsblk -o NAME,MAJ:MIN,RM,SIZE,RO,TYPE,FSTYPE,MOUNTPOINTS
```

기록할 값:

- `ext4`로 표시된 WSL 가상 블록 장치
- `/mnt/d`가 별도 장치로 보이는지
- 읽기 전용(`RO`) 표시가 있는지

WSL의 `lsblk`는 Windows 물리 디스크 전체를 보여주지 않을 수 있다. 이 출력만으로 C:/D:의 물리 독립성을 판정하지 않는다.

## 5. 3단계 — D: mount semantics

### T13-S1-09. `/mnt/d` mount와 파일시스템

```bash
findmnt -T /mnt/d -o TARGET,SOURCE,FSTYPE,OPTIONS
```

기록할 값:

- SOURCE
- FSTYPE (`drvfs`, `9p`, `fuseblk` 등)
- OPTIONS (`rw`, `noatime`, `metadata`, `uid`, `gid` 등)

`/mnt/d`가 mount되지 않았거나 `TARGET`이 `/mnt/d`가 아니면 `D_NOT_MOUNTED`로 중단한다. D:는 data plane 후보일 뿐이며, 이 단계에서 control plane으로 승격하지 않는다.

### T13-S1-10. `/mnt/d` 여유 공간

```bash
df -hT /mnt/d
```

기록할 값:

- Size, Used, Avail, Use%
- Avail이 렌더링·staging에 충분한지

Avail이 20 GiB 미만이면 `LOW_D_HEADROOM`으로 기록한다. 실제 기준은 T13 측정 후 사용자가 결정한다. 이 단계에서는 파일을 만들지 않는다.

### T13-S1-11. `/mnt/d`의 POSIX 의미론 단서

```bash
stat -f -c 'path=%n fs_type=%T block_size=%S' /mnt/d
```

기록할 값:

- `fs_type`
- `block_size`

이 명령은 읽기 전용이다. `flock`, rename, fsync, symlink, permission이 ext4와 같다고 단정하지 않는다. 그 시험은 별도 승인을 받은 T13 3단계에서 scratch 파일로만 수행한다.

### T13-S1-12. WSL mount table 확인

```bash
findmnt -t drvfs,9p,fuseblk,ext4 -o TARGET,SOURCE,FSTYPE,OPTIONS
```

기록할 값:

- `/mnt/d`와 WSL ext4가 어떤 mount type으로 보이는지
- 같은 mount option이 반복되는지

이 출력은 1단계의 마지막 읽기 전용 확인이다. 여기까지의 출력으로 `T13_STORAGE_BASELINE` 표를 채운다.

## 6. 기록표

사용자가 채워서 전달할 표:

| 항목 | 값 |
|---|---|
| Windows 디스크 수 | |
| C: DiskNumber / 모델 | |
| D: DiskNumber / 모델 | |
| C:/D: 물리 관계 | `SAME` / `DIFFERENT` / `UNKNOWN` |
| C: FileSystem / 여유 | |
| D: FileSystem / 여유 | |
| WSL ext4 FSTYPE / 여유 | |
| WSL VHDX 위치 | C: / D: / 기타 |
| `/mnt/d` FSTYPE | |
| `/mnt/d` mount options | |
| 판정 | `READONLY_BASELINE_RECORDED` / `PARTIAL_READONLY_BASELINE` / `BLOCKED` |

## 7. 중단 조건

다음 중 하나가 나오면 다음 명령으로 넘어가지 않는다.

- `Get-Disk` 또는 `Get-Partition` 권한 오류
- C: 또는 D:가 목록에 없음
- D:가 `/mnt/d`에 mount되지 않음
- WSL ext4 FSTYPE가 `ext4`가 아님
- WSL ext4 Avail < 5 GiB
- D: FileSystem이 예상과 다르거나 읽기 전용으로 표시됨
- VHDX 경로를 찾지 못함
- 출력에 접근 거부·I/O 오류가 포함됨

중단 시 현재 출력과 오류 문장을 보존하고, 삭제·재시도·mount 변경을 하지 않는다.

## 8. 1단계 종료 후

1단계가 끝나면 `T13_STORAGE_BASELINE` 표를 검토한다. 그 다음에만 2단계 **읽기 전용 파일 인벤토리**로 넘어간다. 2단계에서도 파일 생성·삭제·이동은 하지 않는다. 3단계의 scratch write/rename/fsync/benchmark, SQLite backup API snapshot, restore-to-scratch는 별도 승인 후에만 수행한다.

현재 읽기 전용 1단계 판정은 **`READONLY_BASELINE_RECORDED`**이다. WSL ext4 FSTYPE와 여유 공간은 확인됐지만, D:의 쓰기 의미론 시험, SQLite backup/restore, Google Drive 재다운로드 검증은 아직 실행하지 않았다. D:의 쓰기 시험은 ext4 기준선을 먼저 검토한 뒤 별도 승인을 받아야 한다.

T13은 계속 **OPEN**이다. 1단계 통과는 운영 전환 승인이 아니다.
