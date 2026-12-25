# [INS] 구현 노트

- 계획: plan/INS_plan_claude-opus-5-6.md
- 구현 커밋: e7e8dd8 (브랜치 기준. 병합 뒤에는 `git log --grep '(INS)' main`으로 찾는다. 리뷰 반영은 review/INS_refine_*.md)

## 아키텍처
`setup.sh` 하나가 전부다. 설정값과 모델 표(이름, 바이트, SHA-256, 저장소)는 맨 위에 있다.

| 명령 | 함수 순서 |
| :--- | :--- |
| `install` | `check_mac` -> `check_models`(해시, 디스크) -> `prepare_source` -> `install_tools` -> `download_models` -> `install_plugin` |
| 공통 | `main`(인수 확인) -> `take_lock`(동시 실행 방지) |
| `uninstall` | `check_stopped`(IINA, 엔진 잠금) -> 삭제 -> `remove_other_copies` -> `remove_models`(질문) |

`cleanup`(EXIT trap)이 임시 폴더를 치우고, 플러그인 교체 중에 멈췄으면 옛 것을 되돌린다.

## 핵심 설계 결정
- 되돌리기는 `cleanup` 한 곳에만 둔다 - `mv` 실패와 Ctrl+C를 같은 코드로 처리한다.
- 원본 폴더는 `BASH_SOURCE`를 맨 위에서 읽어 판단한다 - `curl | bash`일 때 현재 폴더에 우연히 있는 `ras.iinaplugin`을 쓰지 않게.
- 테스트는 가짜 명령 하나가 이름에 따라 다르게 동작하고, 모델은 빈 곳이 디스크를 쓰지 않는 파일로 실제 크기를 흉내 낸다.

## 진행 기록
- INS-M1, M2: `setup.sh`와 `test_setup.py`(18개)를 함께 작성. 임시 HOME에서 실제 curl로 가장 작은 모델을 받아 해시가 맞는 것도 확인.
- INS-M3: 이 Mac에서 설치 -> 원본 폴더 삭제 -> 재생 -> IINA 종료 직후 제거 -> 재시작 -> 재설치.
- INS-M4: README, AGENTS.md, 버전 0.1.0 -> 0.2.0.

## 계획 대비 변경
| 항목 | 계획 | 최종 구현 | 상황과 근본 이유 |
| :--- | :--- | :--- | :--- |
| 개발용 연결 안내 | `iina-plugin link`만 README 개발 절로 | `./setup.sh uninstall`을 먼저 하도록 안내 | 복사본이 있는 채로 연결하면 식별자가 겹쳐 IINA가 경고한다 |
| 잠금 | 엔진 잠금만 `lockf`로 확인 | perl flock(`lock_fd`)으로 엔진 잠금 확인과 동시 실행 방지 | 교차리뷰에서 동시 실행 문제가 나왔다 (INS-R1, R2). 자세한 이유는 review/INS_refine_claude-opus-5-6.md |

## 검증 결과 (2026-12-25, M1 Max 32GB, IINA 1.5.1)
- `python3 -m unittest`: 51개 통과 (약 25초, 리뷰 반영 뒤)
- 실제 설치 뒤 원본 폴더를 지우고 짧은 합성 음성 영상을 재생: 설치된 복사본의 엔진이 떠서 자막 표시까지 로그로 확인
- IINA가 켜져 있으면 제거를 거부. 종료 직후 엔진이 정리 중일 때 제거하면 끝나기를 기다렸다가 지움. 캐시, 로그, 설정, 메뉴가 없고 모델 3개의 해시는 그대로
- push 전이라 한 줄 명령은 "플러그인 원본에 Info.json 파일이 없습니다"로 멈춤 (도구와 모델을 받기 전). push 뒤의 경로는 가짜 압축 파일로만 확인
- 확인하지 못한 것: 실제 `brew install`(이 Mac에는 도구가 모두 있음), 큰 모델의 실제 다운로드, 다른 맥북 (INS-M5), `gen_kor_subtitle` 직접 실행 (모델 해시로 대신함)

## 남은 한계
- 다른 맥북에서 쓰려면 main을 push해야 한다.
- 모델이나 formula의 이름, 주소가 바뀌면 `setup.sh`를 고쳐야 한다.
