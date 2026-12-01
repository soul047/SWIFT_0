# TICKET 색인

T1~T10은 이전 `soul047/swift` 저장소에서 관리하던 프로젝트 이슈를 `soul047/SWIFT_0`로 이관한 것이다.

모든 TICKET은 새 저장소에서 실제 GitHub Issue로 생성되었고, 자세한 목표·선행 조건·작업 체크리스트·완료 기준은 각 이슈 본문에서 관리한다. `GPT/tickets/`에는 이관 당시의 원문 사본도 보존한다.

- [T1 — [T1] 실행 환경·경로·바이너리 기준선 검증](https://github.com/soul047/SWIFT_0/issues/1) · [원문 사본](tickets/T1.md)
- [T2 — [T2] 충돌 초기 조건 HDF5의 물리량 검증](https://github.com/soul047/SWIFT_0/issues/2) · [원문 사본](tickets/T2.md)
- [T3 — [T3] 충돌 YAML 및 EOS 경로 검증](https://github.com/soul047/SWIFT_0/issues/3) · [원문 사본](tickets/T3.md)
- [T4 — [T4] SWIFT 실제 행성 충돌 계산 및 HDF5 스냅샷 생성](https://github.com/soul047/SWIFT_0/issues/4) · [원문 사본](tickets/T4.md)
- [T5 — [T5] universe_simulator Flask 서버 기동 오류 해결](https://github.com/soul047/SWIFT_0/issues/5) · [원문 사본](tickets/T5.md)
- [T6 — [T6] 3D 뷰어에서 실제 HDF5 스냅샷 로딩 및 재생](https://github.com/soul047/SWIFT_0/issues/6) · [원문 사본](tickets/T6.md)
- [T7 — [T7] 충돌 시뮬레이션 MP4 영상 제작 및 검증](https://github.com/soul047/SWIFT_0/issues/7) · [원문 사본](tickets/T7.md)
- [T8 — [T8] 재실행 방지·실행 ID·로그·백업 체계 확립](https://github.com/soul047/SWIFT_0/issues/8) · [원문 사본](tickets/T8.md)
- [T9 — [T9] WoMa 설치·버전·EOS 연동 및 초기 조건 생성 검증](https://github.com/soul047/SWIFT_0/issues/9) · [원문 사본](tickets/T9.md)
- [T10 — [T10] 원시지구와 테이아의 SWIFT fixed-entropy 정착 검증](https://github.com/soul047/SWIFT_0/issues/10) · [원문 사본](tickets/T10.md)

- [T11 — 실행 환경 이식성 확보: 공통 설정·PC별 프로파일 분리 및 설치 재현](https://github.com/soul047/SWIFT_0/issues/11)

## 권장 실행 순서

T1 → T9 → T10 → T2 → T3 → T4 → T5 → T6 → T7

T8(재실행 방지·RUN_ID·로그·백업)은 전 단계에 적용한다. 검증 근거가 없는 항목은 완료로 표시하지 않는다.

T11의 공통화·문서화는 전 단계와 병행한다. 부모 PC 실제 설치 및 재현 시험은 기존 PC 완성 후 별도 승인으로 진행한다.
