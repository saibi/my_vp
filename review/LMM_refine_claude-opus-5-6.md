# [LMM] 리뷰 반영

## 2026-12-25 LMM_review_codex-gpt-6.3-astra.md (대상 커밋 c23bfea)

| ID | 판단 | 처리 |
| :--- | :--- | :--- |
| LMM-R1 | 기각 (llama.cpp 이력으로 확인) | [기각] 지적한 조합(`-rea`는 있고 `-cram`은 없음)은 나온 적이 없다. `common/arg.cpp`에 `-cram`은 2025-10-09(d00cbea63), `-rea`는 2026-03-11(acb7c7906)에 들어갔고 `-np`는 그보다 먼저 있었다. `-rea` 확인으로 셋 다 확인된다. 이 근거를 `setup.sh`에 주석으로 남겼다 |
| LMM-R2 | 일부 타당 (가짜 `brew`가 설치 도중 모델 파일을 만들게 해서 재현) | [확정] 처음 검사 뒤에 생긴 모델 파일도 SHA-256을 확인하고, 다르면 멈춘다 (`verify_model`). 처음에 확인한 모델은 다시 확인하지 않는다 (`check_models`가 받을 것만 `MODEL_TABLE`에 남김). 받는 도중에 생긴 파일을 `mv -f`가 덮어쓰는 것은 그대로 둔다: 검증이 끝난 같은 이름의 모델로 바뀌므로 잘못된 파일이 남지 않는다 |

### 결정
없음.

### 검증
- `python3 -m unittest`: 55개 통과. 새 시험 `test_model_appearing_later_is_verified`는 고치기 전 `setup.sh`에서 실패한다.
- 반영한 `setup.sh`로 M1 Air에 실제 설치하고 재생 확인 (LMM-M4, 구현 노트).
