# [INS] 설치/제거 스크립트

> 아이디어: idea/INS_idea_claude-opus-5-6.md

## 1. 목표
터미널 명령 한 줄로 도구, 모델, 플러그인을 모두 설치하고, 같은 스크립트로 제거한다. 이 Mac과 다른 맥북에서 똑같이 동작한다.

- 버전: 0.1.0 -> 0.2.0
- 성공 기준: 아이디어 문서 6절
- 범위 밖: Homebrew와 IINA 자체의 설치/제거, Intel Mac, 메모리 16GB 미만, Homebrew tap, `.pkg`, IINA의 "GitHub에서 설치"와 자동 업데이트, 엔진과 `main.js`의 동작 변경

## 2. 전체 흐름
```
install:   사전 검사, 플러그인 원본 준비 (여기까지는 설치된 것을 바꾸지 않음) -> 없는 도구만 brew install -> 없는 모델만 다운로드
           -> 플러그인 복사 -> IINA 설정에서 켜기 -> 다음에 할 일 안내
uninstall: IINA와 엔진이 꺼져 있는지 확인 -> 플러그인, 설정, 캐시, 로그 삭제 -> 모델을 지울지 질문
           -> 남긴 도구의 제거 명령 안내
```
- 업데이트는 `install`을 다시 실행하는 것이다. 따로 명령을 만들지 않는다.
- 오래 걸리는 다운로드를 먼저 하고 플러그인을 마지막에 바꾼다. 중간에 실패해도 쓰던 플러그인은 그대로다.

## 3. 단계별 상세

### 1) 사전 검사 (install)
하나라도 걸리면 이유를 한 줄로 알리고 종료 코드 1로 끝낸다. 이 단계에서는 임시 폴더 말고는 아무것도 만들지 않는다.

| 검사 | 방법 | 실패 시 |
| :--- | :--- | :--- |
| Apple Silicon | `uname -m`이 `arm64` | 중단. Apple Silicon인데 나오면 Rosetta를 끈 터미널에서 실행하라고 안내 |
| 메모리 | `sysctl -n hw.memsize`가 17179869184(16GB) 이상 | 중단. 다른 Mac에서 만든 `.ko.srt`를 옮겨 보라고 안내 |
| Homebrew | `/opt/homebrew/bin/brew`가 있음. 엔진과 `main.js`가 이 경로만 쓰므로 PATH의 다른 brew는 보지 않는다 | 중단. https://brew.sh 안내 |
| IINA 1.5 이상 | `$HOME/Applications`, `/Applications` 순서로 `IINA.app`을 찾아 `defaults read <앱>/Contents/Info CFBundleShortVersionString` | 중단. `brew install --cask iina` 안내 |
| 이미 있는 모델 | SHA-256 비교 (6.2GB에 약 4초) | 중단. 파일 경로를 알리고 직접 지운 뒤 다시 실행하라고 안내. 다른 프로그램도 쓰는 파일이라 덮어쓰지 않는다 |
| 디스크 공간 | `df -k "$HOME"`의 여유(1024를 곱해 바이트로 비교)가 (없는 모델마다 전체 크기 - `.part` 크기)의 합 + 2GB 이상. 2GB는 도구와 임시 파일용 어림값 | 중단. 필요한 양과 남은 양을 알림 |
| macOS 15 이상 | `sw_vers -productVersion` | 경고만. Homebrew의 빌드된 패키지가 없어 오래 걸리거나 실패할 수 있음 |

### 2) 도구
- 확인 위치는 `/opt/homebrew/bin`이다. PATH로 찾으면 macOS의 `/usr/bin/python3`를 잘못 잡는다 (`main.js`는 `/opt/homebrew/bin/python3`를 쓴다).

  | 실행 파일 | formula |
  | :--- | :--- |
  | `ffmpeg` | `ffmpeg` |
  | `whisper-server`, `whisper-vad-speech-segments` | `whisper.cpp` |
  | `llama-server` | `llama.cpp` |
  | `python3` | `python` |
- 없는 것만 모아 `brew install`을 한 번 부른다. 이미 있는 도구는 설치 대상에 넣지 않는다 (다른 프로그램에 영향을 줄이기 위해. Homebrew가 의존성을 스스로 올리는 것까지 막지는 않는다).
- 예외: `llama-server --help`에 `-rea,`가 없으면 엔진이 쓰는 옵션이 없는 옛 버전이므로 `llama.cpp`도 목록에 넣는다. `brew install`은 오래된 formula를 올려 준다.
- `brew install` 뒤 실행 파일과 `-rea,`를 다시 확인하고, 없으면 이름을 알리고 중단한다.

### 3) 모델
- 위치는 `~/.cache/whisper-cpp/models` (엔진의 `MODELS`, `gen_kor_subtitle`과 공유). 이름, 크기, SHA-256, 주소를 표 하나로 스크립트에 둔다.

  | 파일 | 바이트 | 저장소 (huggingface.co) |
  | :--- | :--- | :--- |
  | `ggml-large-v3-turbo.bin` | 1624555275 | `ggerganov/whisper.cpp` |
  | `ggml-silero-v6.2.0.bin` | 885098 | `ggml-org/whisper-vad` |
  | `gemma-4-E4B-it-Q4_0.gguf` | 4590807392 | `ggml-org/gemma-4-E4B-it-GGUF` |

  SHA-256은 지금 README에 있는 값을 옮긴다 (이 Mac의 파일로 다시 확인함).
- `<파일>.my_vp.part`로 받는다 (`gen_kor_subtitle`의 `.part`와 겹치지 않는 이름). `curl -fL --retry 3 -C -`로 이어받는다.
- `.part`의 상태별 처리: 링크이거나 예상보다 크면 지우고 처음부터 받는다. 크기가 같으면 받지 않고 해시만 확인한다. 서버가 이어받기를 거부하면 (curl 종료 코드 33) 지우고 처음부터 한 번 더 받는다.
- SHA-256이 맞을 때만 `mv`로 최종 이름을 준다. 다르면 `.part`를 지우고 중단한다. 네트워크 오류면 `.part`를 남기고, 다시 실행하면 이어받는다고 알린다.
- 해시는 `openssl dgst -sha256`으로 구한다 (macOS 기본 openssl로 4.6GB에 2.6초. `shasum`은 세 파일에 19.6초).

### 4) 플러그인
- 원본: 스크립트 옆에 `ras.iinaplugin`이 있으면 그것을, 없으면 (`curl | bash`) `https://github.com/saibi/my_vp/archive/refs/heads/main.tar.gz`를 임시 폴더에 풀어서 쓴다. 사전 검사 바로 다음에 해서, 문제를 도구와 모델을 받기 전에 알린다.
- 원본에 `Info.json`, `main.js`, `engine.py`가 링크가 아닌 일반 파일로 모두 있어야 한다. 아니면 중단한다. 이 세 파일만 복사한다.
- 대상: `~/Library/Application Support/com.colliderli.iina/plugins/io.github.saibi.ras.iinaplugin` (IINA가 직접 설치할 때와 같은 이름이라 IINA의 제거 버튼도 동작한다). 폴더가 없으면 만든다.
- 교체: `plugins` 안에 `mktemp -d`로 숨김 작업 폴더(`.my_vp.XXXXXX`)를 만들어 새 폴더를 완성한다 -> 기존 폴더를 작업 폴더로 옮긴다 -> 새 폴더를 `mv`로 제자리에 둔다. 마지막 `mv`가 실패하면 기존 폴더를 되돌린다. 작업 폴더는 끝날 때 지운다. IINA는 숨김 폴더를 읽지 않는다.
- IINA가 만든 중복 복사본(이름 전체가 `io.github.saibi.ras-<숫자>.iinaplugin`과 맞는 것만)이 있으면 지운다. 제거와 같은 함수를 쓴다.
- 개발용 링크 `plugins/ras.iinaplugin.iinaplugin-dev`가 있으면 링크만 지우고 (`[ -L ]` 확인 뒤 `rm`) 알린다. 식별자가 같은 플러그인이 둘이면 IINA가 경고창을 띄운다.
- `defaults write com.colliderli.iina PluginEnabled.io.github.saibi.ras -bool true`로 켠다.
- IINA가 실행 중이어도 진행하고, 끝에 "IINA를 다시 시작하세요"라고 안내한다.

### 5) 제거 (uninstall)
- `pgrep -x IINA`가 성공하면 "IINA를 종료하고 다시 실행하세요"라고 알리고 아무것도 지우지 않고 끝낸다. IINA를 대신 종료하지는 않는다. 종료 코드가 1(없음)이 아니면 모두 실행 중으로 본다.
- IINA를 끈 직후에는 엔진이 몇 초 동안 정리 중일 수 있다. 잠금 파일 `~/Library/Caches/my_vp/ras/engine.lock`이 있으면 flock으로 최대 10초 기다린다. 얻지 못하면 잠시 뒤 다시 실행하라고 알리고 끝낸다 (변경: `lockf` 대신 macOS 기본 perl의 flock. INS-R2).
- 지우는 것 (없으면 건너뜀, 정해진 경로만):
  - `plugins/io.github.saibi.ras.iinaplugin`, IINA가 중복 설치 때 만드는 `io.github.saibi.ras-<숫자>.iinaplugin`, 개발용 링크(링크만)
  - `plugins/.data/io.github.saibi.ras`, `plugins/.preferences/io.github.saibi.ras.plist`
  - 설정 `PluginEnabled.io.github.saibi.ras` (`PluginOrder`는 IINA가 시작할 때 스스로 정리하므로 두어도 된다)
  - `~/Library/Caches/my_vp/ras` (비면 `my_vp`도), `~/Library/Logs/my_vp-ras.log`, 모델의 `.my_vp.part`
- 모델: 있는 파일 이름과 합계 크기, `gen_kor_subtitle`도 쓴다는 점을 보여주고 `모델도 지울까요? [y/N]`을 묻는다. 입력은 `/dev/tty`에서 읽는다. `y`/`Y`일 때만 위 표의 파일 3개를 지우고, 비었으면 폴더도 지운다. 터미널이 없거나 입력이 끊기면 남기고 정상 종료한다.
- 도구: 지우지 않고 `brew uninstall ffmpeg whisper.cpp llama.cpp python`을 다른 프로그램도 쓸 수 있다는 말과 함께 보여준다.
- `.ko.srt`는 지우지 않는다고 안내한다.

### 전제 검증 결과 (2026-12-25, 이 Mac, IINA 1.5.1)
| 전제 | 결과 |
| :--- | :--- |
| 폴더를 복사하고 `defaults write`로 켜면 IINA가 불러온다 | 확인. 복사만 하면 불러오지 않고, 설정까지 쓰면 불러온다 (`main.js`에 표시 파일을 만드는 줄을 넣어 확인) |
| IINA 실행 중에 설치/제거해도 설정이 되돌아가지 않는다 | 확인. 종료 뒤에도 쓴 값과 지운 상태가 유지되고, 다시 시작하면 불러온다 |
| 모델 이어받기 | 확인. 400000바이트에서 이어받아 해시 일치 |
| `curl \| bash` 중 질문에 답할 수 있다 | 확인. `/dev/tty`에서 읽으면 된다 |
| 셸에서 엔진 잠금을 확인할 수 있다 | 확인. Python `fcntl.flock`으로 잡은 파일에 `lockf -t 0`은 75, 풀릴 때까지 기다리면 0 |
| GitHub 압축 파일을 풀 수 있다 | 확인. `tar -xzf - --strip-components 1`. 단 main이 push되지 않아 아직 `ras.iinaplugin`은 없다 |
| 다른 맥북에서의 동작 | 확인 못 함 (병합과 push 뒤 사용자가 확인) |

## 4. 공통 모듈
- macOS 기본 `/bin/bash` 3.2에서 동작해야 한다 (연관 배열, `mapfile` 사용 금지). `set -euo pipefail`.
- 전체를 함수로 감싸고 마지막 줄에서 `main "$@"`를 부른다. `curl | bash`가 중간에 끊겨도 일부만 실행되지 않는다.
- `curl | bash`에서는 스크립트가 stdin으로 들어온다. 자식 프로세스가 나머지를 읽어 버리지 않도록 `brew`는 `</dev/null`로 실행한다.
- 설치와 제거는 동시에 하나만 돈다. `$TMPDIR/my_vp-setup.lock`에 flock을 건다 (추가: INS-R1).
- 임시 파일은 `mktemp -d`와 `trap ... EXIT`로 치운다. trap이 쓰는 경로는 전역 변수에 둔다 (`local`이면 종료 시점에 `unbound variable`).
- bash 3.2와 `set -u`에서 빈 배열 `"${a[@]}"`과 stdin 실행 때의 `${BASH_SOURCE[0]}`은 오류가 난다. 배열은 길이를 먼저 보고, 뒤의 것은 `${BASH_SOURCE[0]:-}`로 쓴다.
- `pipefail`에서 `llama-server --help | grep -q`는 일치해도 141로 실패할 수 있다. 출력을 변수에 받아 검사한다.
- 출력은 한국어. 오류는 stderr로 `오류: <이유>`.

## 5. 구현 구조
| 파일 | 내용 |
| :--- | :--- |
| `setup.sh` (새 파일) | 위 전부 |
| `test_setup.py` (새 파일) | 자체 검증. 표준 `unittest` |
| `README.md` | 설치/제거 절을 한 줄 명령으로 바꾸고, `iina-plugin link`는 개발 절로 옮긴다 (변경: 식별자가 겹치지 않게 `uninstall`을 먼저 하라고 안내). 메모리 16GB 이상을 적는다 |
| `AGENTS.md` | 구성에 `setup.sh`, 자체 검증 명령을 `python3 -m unittest`(두 파일 모두)로 |
| `VERSION`, `ras.iinaplugin/Info.json` | 0.2.0 |

사용법:
```
curl -fsSL https://raw.githubusercontent.com/saibi/my_vp/main/setup.sh | bash -s install
curl -fsSL https://raw.githubusercontent.com/saibi/my_vp/main/setup.sh | bash -s uninstall
./setup.sh install      # 저장소 폴더에서
```
인수가 없거나 다르면 사용법을 보여주고 종료 코드 2로 끝낸다.

자체 검증 방법: 임시 `HOME`과, 가짜 `brew`, `curl`, `defaults`, `uname`, `sysctl`, `pgrep`, `openssl`, `df`를 둔 폴더를 PATH 맨 앞에 두고 `/bin/bash setup.sh`를 실행한다. 그래서 스크립트는 이 명령들을 절대 경로 없이 부른다. 고정 경로 `/opt/homebrew`와 `/Applications`는 앞에 `${MY_VP_TEST_ROOT:-}`를 붙여 테스트에서만 임시 폴더로 돌린다. 이것이 없으면 이 Mac에서 'brew 없음', 'IINA 없음'을 시험할 수 없고 진짜 `brew install`이 불릴 수 있다. 가짜 명령은 받은 인수를 기록하고, 예상하지 않은 인수면 실패한다. 터미널 없음은 `start_new_session=True`, 질문은 `pty.fork()`로 시험하고 모든 실행에 timeout을 둔다. `defaults`는 `HOME`을 바꿔도 실제 사용자 설정을 고치므로 반드시 가짜를 쓴다.

## 6. 결정 사항
- [확정] 아이디어 단계: INS-I1 (스크립트 하나), INS-I2 (모델은 질문, 도구는 남김), 메모리 16GB 미만은 설치 중단. 더 물을 결정은 없다.

묻지 않고 정한 것 (바꾸고 싶으면 구현 전에 말한다):
- 이미 있는 도구는 업그레이드하지 않는다 (옛 `llama.cpp`만 예외).
- 제거할 때 IINA가 켜져 있으면 대신 끄지 않고 멈춘다.
- 이 Mac에서 `install`을 실행하면 개발용 링크가 복사본으로 바뀐다. 개발할 때는 README의 방법으로 다시 연결한다.

### 계획 리뷰 반영 (2026-12-25, codex-gpt-6.3-astra, 읽기 전용)
구현 전 계획을 리뷰받아 교체 실패 시 복원, `/opt/homebrew` 고정, `.part` 상태 처리, 원본 파일 확인, 중복 복사본, 엔진 잠금 확인, bash 3.2 주의점, 테스트 격리와 완료 기준을 위 본문에 반영했다. 반영하지 않은 것:
- 삭제 경로의 중간 폴더가 링크인지 검사: 사용자가 자기 IINA 폴더를 링크로 옮겨 둔 경우에도 지울 대상은 같으므로 막을 이유가 없다.
- 도구 설치 뒤 디스크 공간 재검사: 공간이 모자라면 curl이 실패하고, 다시 실행하면 이어받는다.
- README 한 줄 명령에 `pipefail` 추가: 받기에 실패하면 curl이 오류를 보여주고 아무것도 실행되지 않는다. 사람이 직접 치는 명령이라 짧은 쪽을 택한다.

## 7. 마일스톤
| # | 내용 | 완료 기준 |
| :--- | :--- | :--- |
| INS-M1 | `setup.sh install` | 자체 검증: Intel, 8GB, brew 없음, IINA 없음/1.4, 공간 부족, 해시가 다른 기존 모델에서 각각 이유를 알리고 `HOME` 아래가 그대로다. 중단된 `.part`를 이어받아 완성하고, 예상보다 큰 `.part`는 처음부터 받으며, 받은 모델의 해시가 다르면 최종 이름이 생기지 않는다. 스크립트를 stdin으로 넣고 가짜 압축 파일을 주면 설치되고, 압축 파일에 플러그인이 없으면 도구와 모델을 받기 전에 멈춘다. 정상 설치 뒤 플러그인 폴더와 켜짐 설정이 있고, 옛 플러그인 파일은 새 내용으로 바뀌며, 교체가 실패하면 옛 플러그인이 남는다. 다시 실행하면 `brew install`과 모델 다운로드를 부르지 않는다. 개발용 링크를 바꿔도 원본 폴더는 그대로다 |
| INS-M2 | `setup.sh uninstall` | 자체 검증: 3절 5)의 항목이 모두 없어지고 다른 플러그인, `.ko.srt`, 링크 원본은 그대로다. 터미널이 없거나 `n`이면 모델이 남고 `y`면 그 3개만 지운다 (pty로 확인). 빈 입력과 EOF에서도 남는다. IINA가 실행 중이거나 엔진 잠금이 잡혀 있으면 아무것도 지우지 않는다. 두 번 실행해도 성공한다 |
| INS-M3 | 이 Mac에서 실제 확인 | 저장소를 임시 폴더로 복사해 `./setup.sh install` -> 그 폴더를 지움 -> IINA에서 자동 자막 동작 -> IINA 종료 직후 제거(모델 남김) -> IINA를 다시 열어 메뉴, 캐시, 로그가 없음 -> 모델 3개의 해시가 그대로임 (`gen_kor_subtitle`이 쓰는 파일) -> 다시 설치 |
| INS-M4 | 문서와 버전 | README의 명령과 스크립트가 일치. `python3 -m unittest`와 문자 규칙 검사 통과. `VERSION`과 `Info.json`이 0.2.0 |
| INS-M5 | 다른 맥북 확인 (사용자, 병합과 push 뒤) | README 한 줄로 설치하고 IINA를 다시 켜면 자동 자막이 나온다. 결과를 구현 노트에 적는다. 이 항목은 병합을 막지 않는다 |
