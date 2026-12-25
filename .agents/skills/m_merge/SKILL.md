---
name: m_merge
description: "구현이 끝난 계획 <ID>의 브랜치를 main에 squash 병합하고 워크트리와 브랜치를 정리한다. 병렬로 먼저 병합된 다른 계획과의 충돌은 워크트리 안에서 양쪽 의도를 살려 해결하고 다시 검증한 뒤 병합한다. 사용법 /m_merge <ID>"
---

# m_merge - main에 병합하고 정리하기

충돌은 항상 **워크트리 안에서** 푼다. 루트의 main에는 검증이 끝난 결과만 커밋 하나로 들어간다. push는 하지 않는다.

## 입력
- `<ID>`: 병합할 계획 ID. 없으면 `git worktree list`의 후보를 보여주고 묻는다.

## 절차
0. **워크트리 찾기**: `AGENTS.md`의 "워크트리" 절차로 `$ROOT`와 `$WT`를 찾는다. 브랜치 `<ID>`가 없으면 병합할 것이 없으므로 새로 만들지 말고 멈춘다.
1. **사전 확인**: 하나라도 아니면 상황을 알리고 어떻게 할지 묻는다.
   - `$WT`에 `impl/<ID>_impl_*.md`가 있고 `plan/README.md`의 상태가 `구현 완료`로 시작한다.
   - `git -C "$WT" status --porcelain`이 비어 있다. 단, 이전 `m_merge`가 하던 병합이 남아 있으면 (`MERGE_HEAD`가 있고 `git -C "$WT" merge-base --is-ancestor MERGE_HEAD main`이 성공) 묻지 말고 2의 충돌 해결부터 이어서 한다. main이 아닌 것을 병합하던 중이면 묻는다.
   - `git -C "$ROOT" branch --show-current`가 `main`이다.
   - `git -C "$ROOT" ls-files -ci --exclude-standard`와 `git -C "$WT" ls-files -ci --exclude-standard`가 모두 비어 있다. 출력이 있으면 git 제외 대상(개인 파일)이 커밋된 것이다: 공개 저장소에 올라갈 수 있고, 병합하면서 같은 이름의 로컬 개인 파일을 경고 없이 덮어쓴다.
   - 교차리뷰 기록이나 실사용 확인이 없는 것은 알리기만 하고 진행한다.
1-1. **이미 병합됐는지 확인** (이전 실행이 정리 전에 끊긴 경우). 해시가 나오면 그 커밋으로 이미 병합된 것이므로 2~4를 건너뛰고 5로 간다 (비교 대상은 그 해시).
   ```
   for c in $(git log --format=%H --grep '(<ID>)' main); do git diff --quiet "$c" <ID> && echo "$c"; done
   ```
2. **main을 브랜치로 병합**: `$WT`에서 `git merge --no-edit main`. 충돌하면 아래 "충돌 해결"대로 풀고 `git add <파일>` 후 `git commit --no-edit`로 커밋한다. 이 단계와 3의 브랜치 커밋은 squash로 사라지므로 메시지 형식을 맞추지 않아도 된다.
   - 병합 뒤 `git diff --quiet main <ID>`가 성공하면 (내용이 같음) 병합할 변경이 없는 것이므로 5로 간다 (비교 대상은 `main`).
3. **버전과 재검증** (`$WT`):
   - **버전**: `git log --full-history --reverse -p main..<ID> -- VERSION`에 이 브랜치가 버전을 올린 커밋이 있으면, 첫 커밋의 `A -> B`로 종류(minor/patch)를 판단한다. main의 현재 버전(`git show main:VERSION`)을 그 종류로 한 번 올린 값이 이 브랜치의 버전이어야 한다. 다르면 고치고, 계획 1절의 `버전: A -> B`를 새 값으로 바꾸며 원래 값과 이유를 괄호로 남긴다. **git 충돌이 없었어도 확인한다** (둘이 같은 값으로 올리면 충돌 없이 하나가 누락된다). 어느 쪽이든 사용자가 직접 지정한 버전이면 적용 전에 묻는다. 버전을 올린 커밋이 없으면 main과 같아야 한다.
   - **인덱스**: `sed -n 's/^| \([A-Z]\{3\}\) |.*/\1/p' plan/README.md | sort | uniq -d`의 출력이 없다 (ID마다 한 행).
   - **충돌 표시 잔재**: `git grep -nE '^(<<<<<<<|>>>>>>>)( |$)'`의 출력이 없다.
   - **동작**: main이 움직였거나 이 단계에서 파일을 고쳤으면, 텍스트 충돌이 없었어도 `AGENTS.md`의 자체 검증을 돌리고, 앱 코드가 바뀌었으면 `AGENTS.md`의 빌드도 한다. 이 스킬의 명령을 고쳤으면 `sh .agents/skills/m_merge/test_merge.sh`도 돌린다. 양쪽이 모두 고친 파일은 합쳐진 결과를 읽고 의미가 맞는지 본다. 실패하면 여기서 고친다. 둘 다 아니면 `m_impl`/`m_review`에서 검증한 내용 그대로이므로 생략한다.
   - 충돌을 풀었거나 버전을 다시 계산했으면 구현 노트 끝에 `## 병합 기록`으로 무엇을 어떻게 합쳤는지 적는다.
   - `AGENTS.md`의 문자 규칙 검사를 통과시키고, 바뀐 것이 있으면 브랜치에 커밋한다.
4. **main에 squash 병합**: 메시지 파일을 워크트리 밖에 만들고 (`<종류>: <요약> (<ID>)`, 본문에 핵심 변경, 마지막 줄은 `AGENTS.md`의 `By ...`) 아래를 한 번에 실행한다.
   ```
   BASE=$(git rev-parse main) &&
   git merge-base --is-ancestor "$BASE" <ID> &&
   NEW=$(git commit-tree "<ID>^{tree}" -p "$BASE" -F <메시지 파일>) &&
   git -C "$ROOT" merge --ff-only "$NEW" && echo "NEW=$NEW"
   ```
   - 조상 확인이나 `--ff-only`가 `Not possible to fast-forward`로 실패하면 그 사이 다른 세션이 main을 바꾼 것이다. 2부터 다시 한다.
   - `would be overwritten by merge`로 실패하면 루트에 커밋 안 된 변경이 겹친 것이다. 파일 목록을 알리고 멈춘다. stash, 삭제, 강제 덮어쓰기는 하지 않는다.
   - `git merge --squash`는 쓰지 않는다. 루트에 스테이징해 둔 다른 변경이 병합 커밋에 섞인다.
5. **정리**: 루트로 이동해서 한다 (지울 폴더 안에 있으면 안 된다).
   - `git diff --quiet <1-1이나 4에서 출력된 해시> <ID>`로 브랜치의 내용이 모두 main에 들어갔는지 확인한다. 다르면 지우지 않고 묻는다. squash라 `git branch -d`는 항상 거부되므로 이 비교가 안전장치다.
   - git 제외 파일은 경고 없이 지워진다. 워크트리에 git 제외 개인 파일이 있고 (`git -C "$WT" status --ignored`, `build/` 같은 산출물은 제외) 루트의 것과 다르면 (`cmp`) 먼저 알리고 묻는다.
   - `git worktree remove "$WT" && git branch -D <ID>`. 추적 안 된 파일 때문에 거부되면 목록을 보여주고 묻는다. `--force`는 쓰지 않는다.
6. **보고**: 병합 커밋, 해결한 충돌, 최종 버전, 검증 결과, 남은 워크트리(`git worktree list`). push는 사용자가 요청할 때만 한다.

## 충돌 해결
- 충돌 파일은 `git diff --name-only --diff-filter=U`로 본다. 병합이 실패했는데 목록이 비었으면 `rerere`가 예전 해결을 자동 적용하고 스테이징한 것이다. `git diff --cached HEAD`로 결과를 확인한 뒤 커밋한다.
- `plan/README.md`: main의 행을 모두 그대로 두고 이 계획의 행만 반영한다. main에 같은 ID의 행이 있으면 (`m_idea`에서 시작한 계획이나 재작업) **그 자리에서** 이 계획의 내용으로 바꾸고, 없으면 표 끝에 둔다.
- `VERSION`: 우선 main의 값으로 풀고, 3에서 다시 계산한다.
- 그 밖의 코드와 문서: `git log --oneline <ID>..main -- <파일>`로 상대 변경의 계획 ID를 찾아 그 계획과 구현 노트를 읽고, **양쪽 의도를 모두 살려** 합친다. `-X ours/theirs`나 한쪽 파일 통째 선택으로 넘기지 않는다.
- 두 계획의 의도가 서로 모순되어 둘 다 살릴 수 없으면 선택지 2~3개와 추천안(이유 포함)으로 사용자에게 **한 번에 하나씩** 묻는다.
