#!/bin/sh
# m_merge, m_idea와 AGENTS.md "워크트리"에 적힌 명령을 문서에서 그대로 꺼내 임시 저장소에서 확인한다 (WKT, IDA).
# 사용: sh .agents/skills/m_merge/test_merge.sh
set -eu
cd "$(dirname "$0")/../../.."
SKILL="$PWD/.agents/skills/m_merge/SKILL.md"; RULES="$PWD/AGENTS.md"; IDEA="$PWD/.agents/skills/m_idea/SKILL.md"
T=$(cd "$(mktemp -d)" && pwd -P); trap 'command rm -rf "$T"' EXIT
fail() { echo "FAIL: $1"; exit 1; }

# 문서에서 $2가 들어 있는 코드 블록을 꺼내 <ID>, <메시지 파일>, <파일>을 채운다
block() {
  awk -v key="$2" '/^ *```/ { if (on && index(buf, key)) printf "%s", buf; on = !on; buf = ""; next } on { buf = buf $0 "\n" }' "$1" \
    | sed -e "s/<ID>/$3/g" -e "s|<메시지 파일>|$T/msg|g" -e "s/<파일>/$3_idea_x.md/g"
}
run() { block "$1" "$2" "$3" > "$T/cmd"; [ -s "$T/cmd" ] || fail "문서에 코드 블록이 없음: $2"; ROOT="$T/r" WT="$T/r/.worktree/$3" sh "$T/cmd" 2>&1; }
check() { run "$RULES" show-toplevel "$1"; }
merged() { run "$SKILL" "for c in" "$1"; }
squash() { echo "feat: $1 ($1)" > "$T/msg"; run "$SKILL" commit-tree "$1"; }
plan() { git worktree add -q -b "$1" ".worktree/$1" main; echo "$1" > ".worktree/$1/$1.txt"; git -C ".worktree/$1" add -A; git -C ".worktree/$1" commit -qm "$1"; }

git init -q -b main "$T/r"; cd "$T/r"
git config user.email t@example.com; git config user.name t; git config rerere.enabled false
printf '.worktree/\npriv\n' > .gitignore; echo a > a; git add -A; git commit -qm base
plan AAA; plan BBB

# 루트의 스테이징된 변경은 보존되고 병합 커밋에 섞이지 않는다
echo user >> a; git add a
squash AAA | grep -q '^NEW=' || fail "squash AAA"
[ "$(git show --format= --name-only main)" = AAA.txt ] || fail "병합 커밋에 다른 변경이 섞임"
[ "$(git diff --cached --name-only)" = a ] || fail "루트의 스테이징 상태가 바뀜"

# 다른 계획이 먼저 병합됐으면 거부한다
before=$(git rev-parse main); squash BBB >/dev/null && fail "낡은 브랜치를 병합함"
[ "$(git rev-parse main)" = "$before" ] || fail "거부했는데 main이 움직임"

# 루트에 겹치는 파일이 있으면 거부하고 파일을 보존한다
git -C .worktree/BBB merge -q --no-edit main; echo mine > BBB.txt
squash BBB >/dev/null && fail "겹치는 파일을 덮어씀"
[ "$(cat BBB.txt)" = mine ] || fail "루트 파일이 바뀜"
command rm BBB.txt; squash BBB >/dev/null || fail "squash BBB"

# 정리 전에 끊기고 main이 더 진행돼도 이미 병합된 것을 알아본다 (WKT-R4)
[ -n "$(merged AAA)" ] || fail "이미 병합된 AAA를 못 알아봄"
plan CCC; [ -z "$(merged CCC || true)" ] || fail "병합 안 된 CCC를 병합됐다고 봄"

# 다른 브랜치로 바뀐 워크트리, git 연결이 끊긴 폴더를 거부한다 (WKT-R1)
check CCC || fail "정상 워크트리를 거부함"
git -C .worktree/CCC switch -q -c other; check CCC && fail "다른 브랜치를 통과시킴"
git -C .worktree/CCC switch -q CCC; command rm .worktree/CCC/.git; check CCC && fail "끊긴 폴더를 통과시킴"
git worktree prune; git switch -q CCC; check CCC && fail "끊긴 폴더인데 루트의 브랜치 이름만 보고 통과시킴"
git switch -q main

# git 제외 파일이 커밋되면 찾아낸다 (WKT-R2)
plan DDD; [ -z "$(git -C .worktree/DDD ls-files -ci --exclude-standard)" ] || fail "ls-files 오탐"
echo x > .worktree/DDD/priv; git -C .worktree/DDD add -f priv
[ "$(git -C .worktree/DDD ls-files -ci --exclude-standard)" = priv ] || fail "커밋된 개인 파일을 못 찾음"
# m_idea의 커밋은 자기 파일 둘만 넣고 루트의 다른 스테이징은 그대로 둔다 (IDA)
mkdir -p idea plan; echo row > plan/README.md; git add plan; git commit -qm index -- plan/README.md
staged=$(git diff --cached); echo doc > idea/EEE_idea_x.md; echo EEE >> plan/README.md; echo "docs: add EEE idea for x" > "$T/msg"
run "$IDEA" "git add idea/" EEE >/dev/null || fail "m_idea 커밋"
[ "$(git show --format= --name-only main | xargs)" = "idea/EEE_idea_x.md plan/README.md" ] || fail "m_idea 커밋에 다른 파일이 섞임"
[ -n "$staged" ] && [ "$(git diff --cached)" = "$staged" ] || fail "m_idea가 루트의 스테이징을 바꿈"
echo "test_merge: OK"
