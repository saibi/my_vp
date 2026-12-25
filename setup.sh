#!/bin/bash
# Copyright (c) 2026 Youngmin Kim
# SPDX-License-Identifier: MIT
#
# 자동 한국어 자막 플러그인과 도구, 모델을 설치하거나 제거한다 (INS). macOS 기본 bash 3.2에서 돈다.
# curl | bash로도 실행하므로 받다가 끊겨도 일부만 실행되지 않게 마지막 줄에서만 main을 부른다.
set -euo pipefail

ID=io.github.saibi.ras
DOMAIN=com.colliderli.iina
FILES="Info.json main.js engine.py"
TARBALL=https://github.com/saibi/my_vp/archive/refs/heads/main.tar.gz
PLUGINS="$HOME/Library/Application Support/$DOMAIN/plugins"
DEST="$PLUGINS/$ID.iinaplugin"
DEV_LINK="$PLUGINS/ras.iinaplugin.iinaplugin-dev"  # iina-plugin link가 만드는 이름
CACHE="$HOME/Library/Caches/my_vp/ras"
LOG="$HOME/Library/Logs/my_vp-ras.log"
MODELS="$HOME/.cache/whisper-cpp/models"  # gen_kor_subtitle과 공유
# 이름, 바이트, SHA-256, Hugging Face 저장소. 어느 것을 쓸지는 엔진의 pick_models와 같아야 한다
COMMON_MODELS="\
ggml-silero-v6.2.0.bin 885098 2aa269b785eeb53a82983a20501ddf7c1d9c48e33ab63a41391ac6c9f7fb6987 ggml-org/whisper-vad"
FULL_MODELS="\
ggml-large-v3-turbo.bin 1624555275 1fc70f774d38eb169993ac391eea357ef47c88757ef72ee5943879b7e8e2bc69 ggerganov/whisper.cpp
gemma-4-E4B-it-Q4_0.gguf 4590807392 a555b900214b477d8880e7832e0b8925e139b0159640036b09fe472b6f2097f2 ggml-org/gemma-4-E4B-it-GGUF"
LIGHT_MODELS="\
ggml-large-v3-turbo-q5_0.bin 574041195 394221709cd5ad1f40c46e6031ca61bce88931e6e088c188294c6d5a55ffa7e2 ggerganov/whisper.cpp
gemma-4-E2B-it-Q4_0.gguf 2841481184 8e30dff3ac4c8434c49a7036fa15564bdbb6044e42bf04550bf1a096ad7e6a52 ggml-org/gemma-4-E2B-it-GGUF"
MODEL_TABLE="$COMMON_MODELS"$'\n'"$FULL_MODELS"$'\n'"$LIGHT_MODELS"  # 설치할 때는 use_models가 이 Mac의 것만 남긴다
FULL_MEMORY=17179869184  # 16GB. 이보다 작으면 가벼운 모델을 쓴다 (LMM)
MARGIN=2000000000       # 도구와 임시 파일 몫으로 남길 디스크 공간 (어림값)
ROOT="${MY_VP_TEST_ROOT:-}"  # test_setup.py 전용
BIN="$ROOT/opt/homebrew/bin"  # 엔진과 main.js가 이 경로만 쓴다
SCRIPT="${BASH_SOURCE[0]:-}"  # curl | bash면 비어 있다
LOCK="${TMPDIR:-/tmp}/my_vp-setup.lock"
SOURCE="" WORK="" STAGE="" SWAPPING=""

usage() {
  cat <<'END'
사용법: setup.sh install     도구, 모델(메모리에 따라 약 3.4GB 또는 6.2GB), 플러그인을 설치합니다.
                             다시 실행하면 업데이트합니다
        setup.sh uninstall   플러그인, 캐시, 로그를 지웁니다. 모델은 지울지 물어봅니다
END
}

say() { printf '%s\n' "$@"; }

fail() {
  printf '오류: %s\n' "$*" >&2
  exit 1
}

cleanup() {
  # 플러그인을 바꾸다 멈췄으면 옛 것을 되돌린다. 되돌리지 못하면 지우지 않고 남긴다
  if [ -n "$SWAPPING" ]; then
    [ -e "$STAGE/new" ] || rm -rf "$DEST"  # 이미 제자리로 옮긴 새 플러그인
    if [ -e "$STAGE/old" ] && ! mv "$STAGE/old" "$DEST"; then
      printf '이전 플러그인이 여기에 있습니다: %s\n' "$STAGE/old" >&2
      STAGE=""
    fi
  fi
  [ -z "$STAGE" ] || rm -rf "$STAGE"
  [ -z "$WORK" ] || rm -rf "$WORK"
}

# 열린 파일 번호 $1에 flock을 건다. $2초까지 기다린다. 이 셸이 끝나면 (강제 종료여도) 저절로 풀린다
lock_fd() {
  perl -e 'open(my $f, ">>&=", $ARGV[0]) or exit 1;
    for (0 .. $ARGV[1] * 5) { exit 0 if flock($f, 6); select(undef, undef, undef, 0.2) } exit 1' "$1" "$2"
}

# 두 실행이 같은 .part에 쓰면 검증이 끝난 모델까지 망가진다
take_lock() {
  exec 9>>"$LOCK"
  lock_fd 9 0 || fail "다른 터미널에서 설치나 제거가 진행 중입니다. 끝난 뒤 다시 실행하세요."
}

file_size() { stat -L -f %z "$1"; }

sha256() {
  local output
  output=$(openssl dgst -sha256 "$1") && printf '%s' "${output##* }"
}

gigabytes() { printf '%d.%dGB' $(($1 / 1000000000)) $(($1 / 100000000 % 10)); }

# ---------- 설치 ----------

check_mac() {
  local app version major minor
  [ "$(uname -m)" = arm64 ] ||
    fail "Apple Silicon Mac에서만 쓸 수 있습니다. Apple Silicon Mac이라면 Rosetta를 끈 터미널에서 다시 실행하세요."
  [ -x "$BIN/brew" ] || fail "Homebrew가 필요합니다. https://brew.sh 에서 설치한 뒤 다시 실행하세요."

  app="$HOME/Applications/IINA.app"
  [ -d "$app" ] || app="$ROOT/Applications/IINA.app"
  [ -d "$app" ] || fail "IINA가 필요합니다. brew install --cask iina 로 설치한 뒤 다시 실행하세요."
  version=$(defaults read "$app/Contents/Info" CFBundleShortVersionString) || fail "IINA 버전을 읽을 수 없습니다: $app"
  IFS=. read -r major minor _ <<<"$version.0"
  major=${major%%[!0-9]*} minor=${minor%%[!0-9]*}
  [ $((${major:-0} * 1000 + ${minor:-0})) -ge 1005 ] || fail "IINA 1.5 이상이 필요합니다 (지금: $version). IINA를 업데이트한 뒤 다시 실행하세요."

  version=$(sw_vers -productVersion)
  [ "${version%%.*}" -ge 15 ] ||
    say "주의: macOS $version 에는 Homebrew의 빌드된 패키지가 없어 도구 설치가 오래 걸리거나 실패할 수 있습니다."
}

use_models() {
  local memory
  memory=$(sysctl -n hw.memsize)
  if [ "$memory" -ge "$FULL_MEMORY" ]; then
    MODEL_TABLE="$COMMON_MODELS"$'\n'"$FULL_MODELS"
  else
    MODEL_TABLE="$COMMON_MODELS"$'\n'"$LIGHT_MODELS"
    say "메모리가 16GB보다 작아 가벼운 모델을 씁니다. 번역이 조금 덜 자연스러울 수 있습니다."
  fi
}

# 이미 있는 모델 $1의 SHA-256이 $2인지. 다른 프로그램도 쓰는 파일이라 다르면 덮어쓰지 않고 멈춘다
verify_model() {
  say "모델 확인 중: $1"
  { [ -f "$MODELS/$1" ] && [ "$(sha256 "$MODELS/$1")" = "$2" ]; } ||
    fail "모델 파일이 예상과 다릅니다. 지워도 되는 파일이면 지우고 다시 실행하세요: $MODELS/$1"
}

check_models() {
  local name size sha repo part got need=0 free missing=""
  while read -r name size sha repo <&3; do
    if [ -e "$MODELS/$name" ]; then
      verify_model "$name" "$sha"
      continue
    fi
    missing="$missing$name $size $sha $repo"$'\n'
    part="$MODELS/$name.my_vp.part" got=0
    if [ -f "$part" ] && [ ! -L "$part" ]; then got=$(file_size "$part"); fi
    [ "$got" -le "$size" ] || got=$size  # 크기가 넘는 파일은 지우고 다시 받으므로 그만큼 비워진다
    need=$((need + size - got))
  done 3<<<"$MODEL_TABLE"
  need=$((need + MARGIN))
  free=$(($(df -Pk "$HOME" | awk 'NR == 2 { print $4 }') * 1024))
  [ "$free" -ge "$need" ] || fail "디스크 공간이 부족합니다. $(gigabytes "$need")가 필요한데 $(gigabytes "$free")가 남았습니다."
  MODEL_TABLE="$missing"  # download_models가 받을 것
}

prepare_source() {
  local name
  if [ -n "$SCRIPT" ] && [ -d "$(dirname "$SCRIPT")/ras.iinaplugin" ]; then
    SOURCE="$(dirname "$SCRIPT")/ras.iinaplugin"
  else
    say "플러그인을 받는 중"
    WORK=$(mktemp -d)
    curl -fsSL "$TARBALL" | tar -xzf - -C "$WORK" --strip-components 1 || fail "플러그인을 받지 못했습니다: $TARBALL"
    SOURCE="$WORK/ras.iinaplugin"
  fi
  for name in $FILES; do
    if [ ! -f "$SOURCE/$name" ] || [ -L "$SOURCE/$name" ]; then fail "플러그인 원본에 $name 파일이 없습니다."; fi
  done
}

# 도구 $1에 엔진이 쓰는 옵션 $2가 있는지. 옛 버전에는 없다
has_option() {
  local help
  [ -x "$BIN/$1" ] || return 1
  help=$("$BIN/$1" --help </dev/null 2>&1) || true
  [[ "$help" == *"$2,"* ]]
}

missing_formulas() {
  [ -x "$BIN/ffmpeg" ] || echo ffmpeg
  if [ ! -x "$BIN/whisper-vad-speech-segments" ] || ! has_option whisper-server -nlp; then echo whisper.cpp; fi
  has_option llama-server -rea || echo llama.cpp  # -np와 -cram은 -rea보다 먼저 생겼다
  [ -x "$BIN/python3" ] || echo python
}

install_tools() {
  local missing
  missing=$(missing_formulas)
  [ -n "$missing" ] || return 0
  say "도구 설치 중: $(echo $missing)"
  # stdin은 curl | bash일 때 이 스크립트 자신이다
  "$BIN/brew" install $missing </dev/null 9>&- || fail "도구를 설치하지 못했습니다. 위의 Homebrew 메시지를 확인하세요."
  missing=$(missing_formulas)
  [ -z "$missing" ] || fail "설치한 뒤에도 필요한 도구가 없거나 버전이 낮습니다:" $missing
}

download_models() {
  local name size sha repo part url status
  while read -r name size sha repo <&3; do
    [ -n "$name" ] || continue  # 받을 것이 없으면 빈 줄 하나가 온다
    if [ -e "$MODELS/$name" ]; then  # 도구를 설치하는 동안 다른 프로그램이 만들었다
      verify_model "$name" "$sha"
      continue
    fi
    say "모델 받는 중: $name ($(gigabytes "$size"))"
    mkdir -p "$MODELS"
    part="$MODELS/$name.my_vp.part"
    url="https://huggingface.co/$repo/resolve/main/$name"
    if [ -L "$part" ] || [ ! -f "$part" ] || [ "$(file_size "$part")" -gt "$size" ]; then rm -f "$part"; fi
    if [ ! -e "$part" ] || [ "$(file_size "$part")" -lt "$size" ]; then
      status=0
      curl -fL --progress-bar --retry 3 -C - -o "$part" "$url" || status=$?
      if [ "$status" = 33 ]; then  # 서버가 이어받기를 거부함
        rm -f "$part"
        status=0
        curl -fL --progress-bar --retry 3 -o "$part" "$url" || status=$?
      fi
      [ "$status" = 0 ] || fail "모델을 받지 못했습니다 ($name). 다시 실행하면 이어서 받습니다."
    fi
    if [ "$(sha256 "$part")" != "$sha" ]; then
      rm -f "$part"
      fail "받은 모델이 예상과 달라 지웠습니다 ($name). 다시 실행해 보세요."
    fi
    mv -f "$part" "$MODELS/$name"
  done 3<<<"$MODEL_TABLE"
}

install_plugin() {
  local name
  mkdir -p "$PLUGINS"
  STAGE=$(mktemp -d "$PLUGINS/.my_vp.XXXXXX")  # IINA는 숨김 폴더를 읽지 않는다
  mkdir "$STAGE/new"
  for name in $FILES; do cp "$SOURCE/$name" "$STAGE/new/"; done
  SWAPPING=1  # 여기부터 실패하면 cleanup이 옛 것을 되돌린다
  if [ -e "$DEST" ] || [ -L "$DEST" ]; then mv "$DEST" "$STAGE/old"; fi
  mv "$STAGE/new" "$DEST" || fail "플러그인을 설치하지 못했습니다."
  defaults write "$DOMAIN" "PluginEnabled.$ID" -bool true || fail "IINA 설정에서 플러그인을 켜지 못했습니다."
  SWAPPING=""
  remove_other_copies
}

install() {
  check_mac
  use_models
  check_models
  prepare_source
  install_tools
  download_models
  install_plugin
  say "" "설치했습니다."
  if pgrep -x IINA >/dev/null; then say "IINA를 완전히 종료(Command+Q)했다가 다시 여세요."; fi
  say "영상을 열고 Option+Command+K를 누르면 자막이 켜집니다."
}

# ---------- 제거 ----------

# 식별자가 같은 플러그인이 둘이면 IINA가 경고한다. IINA가 만든 중복 복사본과 개발용 링크를 지운다
remove_other_copies() {
  local path
  for path in "$PLUGINS/$ID"-*.iinaplugin; do
    if [[ "${path##*/}" =~ ^io\.github\.saibi\.ras-[0-9]+\.iinaplugin$ ]]; then rm -rf "$path"; fi
  done
  if [ -L "$DEV_LINK" ]; then
    rm "$DEV_LINK"
    say "개발용 링크를 지웠습니다 (원본 폴더는 그대로입니다)."
  fi
}

check_stopped() {
  local status=0
  pgrep -x IINA >/dev/null || status=$?
  [ "$status" = 1 ] || fail "IINA를 종료(Command+Q)하고 다시 실행하세요. 아무것도 지우지 않았습니다."
  [ -e "$CACHE/engine.lock" ] || return 0
  # IINA를 끈 직후에는 엔진이 몇 초 동안 정리한다
  exec 8>>"$CACHE/engine.lock"
  lock_fd 8 10 || fail "자막 엔진이 아직 정리 중입니다. 잠시 뒤 다시 실행하세요. 아무것도 지우지 않았습니다."
}

remove_models() {
  local name size sha repo total=0 found="" answer=""
  while read -r name size sha repo <&3; do
    rm -f "$MODELS/$name.my_vp.part"
    [ -f "$MODELS/$name" ] || continue
    found="$found $name"
    total=$((total + $(file_size "$MODELS/$name")))
  done 3<<<"$MODEL_TABLE"
  [ -n "$found" ] || return 0

  say "" "남아 있는 모델 ($(gigabytes "$total"), $MODELS):"
  printf '  %s\n' $found
  if { : </dev/tty; } 2>/dev/null; then
    printf 'gen_kor_subtitle 같은 다른 프로그램도 쓸 수 있습니다. 모델도 지울까요? [y/N] ' >/dev/tty
    read -r answer </dev/tty || answer=""
  fi
  case "$answer" in
    y | Y)
      for name in $found; do rm -f "$MODELS/$name"; done
      rmdir "$MODELS" 2>/dev/null || true
      say "모델을 지웠습니다."
      ;;
    *) say "모델은 남겨 두었습니다." ;;
  esac
}

uninstall() {
  check_stopped
  rm -rf "$DEST" "$PLUGINS/.data/$ID" "$CACHE"
  rm -f "$PLUGINS/.preferences/$ID.plist" "$LOG"
  rmdir "${CACHE%/*}" 2>/dev/null || true
  remove_other_copies
  if defaults read "$DOMAIN" "PluginEnabled.$ID" >/dev/null 2>&1; then
    defaults delete "$DOMAIN" "PluginEnabled.$ID" || fail "IINA 설정에서 플러그인 항목을 지우지 못했습니다. 다시 실행해 보세요."
  fi
  say "플러그인, 캐시, 로그를 지웠습니다. 영상 옆에 저장된 .ko.srt 파일은 그대로 있습니다."
  remove_models
  say "" "도구는 다른 프로그램도 쓸 수 있어 남겨 두었습니다. 필요 없으면 직접 지우세요:" \
    "  brew uninstall ffmpeg whisper.cpp llama.cpp python"
}

main() {
  if [ $# != 1 ] || { [ "$1" != install ] && [ "$1" != uninstall ]; }; then
    usage >&2
    exit 2
  fi
  trap cleanup EXIT
  take_lock
  "$1"
}

main "$@"
