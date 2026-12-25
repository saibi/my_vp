# my_vp

자막 없는 영상을 IINA에서 재생하면서, 이 Mac 안에서 음성을 인식하고 번역해 한국어 자막을 바로 띄우는 IINA 플러그인입니다. 영상과 음성은 밖으로 보내지 않습니다.

## 필요한 것
- Apple Silicon Mac, 메모리 16GB 이상 (M1 Max 32GB에서만 확인). 켜 둔 동안 메모리를 약 7GB 씁니다.
- [Homebrew](https://brew.sh), [IINA](https://iina.io) 1.5 이상
- 저장 공간 약 8GB (모델 약 6.2GB 포함)

## 설치
```
curl -fsSL https://raw.githubusercontent.com/saibi/my_vp/main/setup.sh | bash -s install
```
없는 도구(ffmpeg, whisper.cpp, llama.cpp, python)와 모델을 받고, 플러그인을 설치해 켭니다. 끝나면 IINA를 다시 시작합니다. 모델을 받다가 끊기면 같은 명령을 다시 실행합니다. 이어서 받습니다.

업데이트도 같은 명령입니다. 이미 있는 도구와 모델은 그대로 두고, 필요한 옵션이 없는 옛 `llama.cpp`만 업데이트합니다.

## 제거
IINA를 종료하고 실행합니다.
```
curl -fsSL https://raw.githubusercontent.com/saibi/my_vp/main/setup.sh | bash -s uninstall
```
플러그인, 캐시, 로그를 지우고, 모델은 지울지 물어봅니다. Homebrew 도구와 영상 옆에 저장된 `.ko.srt`는 남깁니다.

## 사용
- 영상을 열고 메뉴 막대의 플러그인 > "자동 자막 사용"을 누르거나 `Option+Command+K`를 누릅니다. 다시 누르면 꺼집니다.
- 처음 켜거나 멀리 건너뛰면 재생은 계속되고, 몇 초 뒤부터 자막이 나옵니다.
- 영상 전체를 처리하면 영상 옆에 `<영상 이름>.ko.srt`로 저장합니다. 같은 이름의 파일이 있으면 덮어쓰지 않습니다.
- 처리한 부분은 `~/Library/Caches/my_vp/ras/`에 남아, 다시 켜면 바로 표시됩니다.
- 한 번에 창 하나에서만 쓸 수 있고, 로컬 파일만 지원합니다.
- 문제가 있으면 `~/Library/Logs/my_vp-ras.log`를 봅니다 (영상 경로가 들어 있으니 공개할 때 주의).

## 개발
- 자체 검증: `python3 -m unittest` (엔진 `test_engine`, 설치/제거 `test_setup`)
- 저장소의 플러그인을 바로 쓰려면 설치된 것을 지우고 (캐시와 로그도 지워집니다) 연결한 뒤 IINA 설정 > 플러그인에서 켭니다. `./setup.sh install`을 실행하면 다시 복사본으로 바뀝니다.
  ```
  ./setup.sh uninstall
  /Applications/IINA.app/Contents/MacOS/iina-plugin link "$(pwd)/ras.iinaplugin"
  ```
- 아이디어/계획/구현/리뷰 기록: `idea/`, `plan/`, `impl/`, `review/`
- 에이전트 작업 규칙: [AGENTS.md](AGENTS.md)
