# 자동 한국어 자막 (my_vp)

자막 없는 영상을 [IINA](https://iina.io)에서 재생하면서 한국어 자막을 바로 띄우는 macOS용 플러그인입니다. 음성 인식과 번역을 모두 이 Mac 안에서 합니다.

- 재생 위치보다 앞서 처리하므로, 따라잡은 뒤에는 자막이 늦지 않습니다.
- 영상, 음성, 자막을 밖으로 보내지 않습니다. 인터넷은 설치할 때만 씁니다.
- 외국어는 한국어로 번역하고, 한국어는 그대로 받아 적습니다.
- 멀리 건너뛰면 그 위치부터 먼저 처리합니다.
- 한 번 만든 자막은 보관해 다음에 바로 보여주고, 다 만들면 `.ko.srt` 파일로 저장합니다.

## 필요한 것
- Apple Silicon Mac
- [Homebrew](https://brew.sh), [IINA](https://iina.io) 1.5 이상
- 저장 공간과 메모리. 설치할 때 Mac의 메모리에 맞는 모델을 자동으로 고릅니다.

| Mac의 메모리 | 모델 | 필요한 저장 공간 | 자막을 만드는 동안 쓰는 메모리 |
| :--- | :--- | :--- | :--- |
| 16GB 이상 | Whisper large-v3-turbo, Gemma 4 E4B (약 6.2GB) | 약 8.2GB | 약 7GB |
| 16GB 미만 | 압축한 Whisper large-v3-turbo, Gemma 4 E2B (약 3.4GB) | 약 5.4GB | 약 4GB |

16GB 미만에서 쓰는 모델은 번역이 조금 더 직역투입니다.

Intel Mac에는 설치되지 않습니다. 그런 Mac에서는 다른 Mac에서 만든 `.ko.srt`를 영상과 같은 폴더에 옮겨 두고 보면 됩니다. 이때는 플러그인이 필요 없습니다.

## 설치
```
curl -fsSL https://raw.githubusercontent.com/saibi/my_vp/main/setup.sh | bash -s install
```
없는 도구(ffmpeg, whisper.cpp, llama.cpp, python)와 모델을 받고, 플러그인을 설치해 켭니다. 끝나면 IINA를 완전히 종료했다가 다시 엽니다. 모델을 받다가 끊기면 같은 명령을 다시 실행합니다. 이어서 받습니다.

실행할 내용을 먼저 보고 싶으면 [setup.sh](setup.sh)를 읽어 보거나, 저장소를 clone해서 `./setup.sh install`로 설치합니다.

### 업데이트
설치 명령을 다시 실행합니다. 이미 있는 도구와 모델은 그대로 두고, 필요한 옵션이 없는 옛 `llama.cpp`와 `whisper.cpp`만 업데이트합니다.

### 제거
IINA를 종료하고 실행합니다.
```
curl -fsSL https://raw.githubusercontent.com/saibi/my_vp/main/setup.sh | bash -s uninstall
```
플러그인, 캐시, 로그를 지우고, 모델은 지울지 물어봅니다. Homebrew 도구와 영상 옆에 저장된 `.ko.srt`는 남깁니다.

## 사용
1. IINA에서 영상을 엽니다.
2. `Option+Command+K`를 누르거나 메뉴 막대의 플러그인 > "자동 자막 사용"을 누릅니다. 다시 누르면 꺼집니다.
3. 재생은 멈추지 않고, 약 6~9초 뒤부터 자막이 나옵니다. 멀리 건너뛰어도 비슷하게 걸립니다 (M1 Max에서 측정).

영상 전체를 처리하면 모델을 내려 메모리를 돌려주고, 영상 옆에 `<영상 이름>.ko.srt`로 저장합니다.
- 처리하지 못한 구간이 있거나 대사가 없으면 파일로 저장하지 않고, 영상 폴더에 쓸 수 없으면 캐시에만 보관합니다.
- 같은 이름의 파일이 있으면 덮어쓰지 않습니다.
- 저장된 파일을 지워도 같은 위치에 다시 만들지는 않습니다. 화면에는 캐시의 자막이 계속 나옵니다.

도중에 꺼도 처리한 부분은 `~/Library/Caches/my_vp/ras/`에 남아, 다시 켜면 이어서 합니다.

## 알려진 한계
- 로컬 파일만 지원하고, 한 번에 창 하나에서만 쓸 수 있습니다.
- 처리 속도는 M1 Max 32GB에서 재생의 약 3배, M1 MacBook Air 8GB에서 약 1.2배(대사가 쉴 새 없는 영화)에서 2배(보통 영화)입니다. M1 Air의 값은 IINA로 재생하지 않고 처리만 해서 잰 것이고, 실제 재생은 대사가 적은 영화로 6분 동안만 확인했습니다. M1 Air에서는 다른 무거운 앱과 함께 쓰면 자막이 재생을 따라가지 못할 수 있습니다.
- M1 Air에서는 설치한 뒤 처음 켤 때 첫 자막까지 1분쯤 걸릴 수 있습니다.
- 영화 한 편 전체, 실제 한국어 영화, 외장 디스크의 영상은 아직 확인하지 못했습니다.
- 켜거나 건너뛴 직후 몇 초의 대사는 자막 없이 지나갑니다.
- 번역 품질은 작은 로컬 모델 수준입니다. 반말과 존댓말이 섞일 수 있고, 잘못 들은 대사는 그대로 번역됩니다.
- 번역 모델이 형식에 맞지 않는 답을 세 번 이어서 내면 그 대사는 원문으로 남고, 다시 켜도 번역하지 않습니다.
- `.ko.srt`가 있는 영상에서 다시 켜면 같은 내용의 자막 트랙이 두 개 보입니다.

## 문제 해결
| 화면에 나오는 문구 | 할 일 |
| :--- | :--- |
| Homebrew python이 없습니다 / 설치가 필요합니다: ... | 설치 명령을 다시 실행합니다. |
| 다른 창에서 사용 중입니다 | 다른 창에서 자동 자막을 끈 뒤, 보려는 창에서 켭니다. |
| 로컬 파일만 지원합니다 | 스트리밍이나 URL로 연 영상에는 쓸 수 없습니다. |
| 일부 구간을 처리하지 못해 파일로 저장하지 않았습니다 | 껐다가 다시 켜면 처리하지 못한 구간만 다시 시도합니다. |
| 자동 자막이 오류로 끝났습니다 | 아래 로그를 봅니다. |

로그는 `~/Library/Logs/my_vp-ras.log`에 있습니다. 영상 경로가 들어 있으니 공개할 때 주의하세요.

## 동작 방식
```
ffmpeg(음성 추출) -> Silero VAD(말하는 구간 찾기) -> Whisper(인식) -> Gemma 4(번역) -> IINA 자막 트랙
```
플러그인(`main.js`)은 메뉴를 만들고 엔진(`engine.py`)을 실행합니다. 엔진은 재생 위치를 보면서 그 뒤의 음성을 조금씩 처리하고, 만든 자막을 IINA에 붙입니다. 설계와 측정 기록은 [impl/](impl/)에 있습니다.

## 개발
- 자체 검증: `python3 -m unittest` (엔진 `test_engine`, 설치/제거 `test_setup`)
- 저장소의 플러그인을 바로 쓰려면 설치된 것을 지우고 (캐시와 로그도 지워집니다) 연결한 뒤 IINA 설정 > 플러그인에서 켭니다. `./setup.sh install`을 실행하면 다시 복사본으로 바뀝니다.
  ```
  ./setup.sh uninstall
  /Applications/IINA.app/Contents/MacOS/iina-plugin link "$(pwd)/ras.iinaplugin"
  ```
- 아이디어/계획/구현/리뷰 기록: `idea/`, `plan/`, `impl/`, `review/`
- 에이전트 작업 규칙: [AGENTS.md](AGENTS.md)

## 라이선스
이 저장소의 코드는 [MIT 라이선스](LICENSE)입니다. 저작권 표시와 라이선스 문구를 남기면 자유롭게 쓰고, 고치고, 배포할 수 있습니다.

아래 프로그램과 모델은 이 저장소에 들어 있지 않습니다. 각 배포처에서 따로 받으며, 각자의 라이선스를 따릅니다.

| 구성 요소 | 라이선스 |
| :--- | :--- |
| [IINA](https://github.com/iina/iina) | GPL-3.0 |
| [whisper.cpp](https://github.com/ggml-org/whisper.cpp), [llama.cpp](https://github.com/ggml-org/llama.cpp) | MIT |
| [FFmpeg](https://formulae.brew.sh/formula/ffmpeg) (Homebrew 빌드) | GPL-3.0-or-later |
| [Python](https://www.python.org) | Python-2.0 (PSF) |
| [Whisper large-v3-turbo](https://huggingface.co/ggerganov/whisper.cpp) 모델 | MIT |
| [Silero VAD](https://huggingface.co/ggml-org/whisper-vad) 모델 | MIT |
| [Gemma 4 E4B](https://huggingface.co/ggml-org/gemma-4-E4B-it-GGUF), [Gemma 4 E2B](https://huggingface.co/ggml-org/gemma-4-E2B-it-GGUF) 모델 | Apache-2.0 |
