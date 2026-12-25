# my_vp

자막 없는 영상을 IINA에서 재생하면서, 이 Mac 안에서 음성을 인식하고 번역해 한국어 자막을 바로 띄우는 IINA 플러그인입니다. 영상과 음성은 밖으로 보내지 않습니다.

## 필요한 것
- Apple Silicon Mac (M1 Max 32GB에서만 확인), [IINA](https://iina.io) 1.5 이상
- 켜 둔 동안 메모리 약 7GB, 모델 저장 공간 약 6.2GB

## 설치
1. 도구를 설치합니다.
   ```
   brew install ffmpeg whisper.cpp llama.cpp python
   ```
2. 모델을 내려받고 SHA-256이 아래와 같은지 확인합니다.
   ```
   mkdir -p ~/.cache/whisper-cpp/models && cd ~/.cache/whisper-cpp/models
   curl -fL -O https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-large-v3-turbo.bin
   curl -fL -O https://huggingface.co/ggml-org/whisper-vad/resolve/main/ggml-silero-v6.2.0.bin
   curl -fL -O https://huggingface.co/ggml-org/gemma-4-E4B-it-GGUF/resolve/main/gemma-4-E4B-it-Q4_0.gguf
   shasum -a 256 *
   # a555b900214b477d8880e7832e0b8925e139b0159640036b09fe472b6f2097f2  gemma-4-E4B-it-Q4_0.gguf
   # 1fc70f774d38eb169993ac391eea357ef47c88757ef72ee5943879b7e8e2bc69  ggml-large-v3-turbo.bin
   # 2aa269b785eeb53a82983a20501ddf7c1d9c48e33ab63a41391ac6c9f7fb6987  ggml-silero-v6.2.0.bin
   ```
3. 이 저장소 폴더로 돌아와 플러그인을 연결합니다. 폴더를 옮기거나 지우면 연결이 끊어집니다.
   ```
   /Applications/IINA.app/Contents/MacOS/iina-plugin link "$(pwd)/ras.iinaplugin"
   ```
4. IINA 설정 > 플러그인에서 "자동 한국어 자막"을 켜고 IINA를 다시 시작합니다.

지우려면 `iina-plugin unlink`에 같은 경로를 줍니다.

## 사용
- 영상을 열고 메뉴 막대의 플러그인 > "자동 자막 사용"을 누르거나 `Option+Command+K`를 누릅니다. 다시 누르면 꺼집니다.
- 처음 켜거나 멀리 건너뛰면 재생은 계속되고, 몇 초 뒤부터 자막이 나옵니다.
- 영상 전체를 처리하면 영상 옆에 `<영상 이름>.ko.srt`로 저장합니다. 같은 이름의 파일이 있으면 덮어쓰지 않습니다.
- 처리한 부분은 `~/Library/Caches/my_vp/ras/`에 남아, 다시 켜면 바로 표시됩니다.
- 한 번에 창 하나에서만 쓸 수 있고, 로컬 파일만 지원합니다.
- 문제가 있으면 `~/Library/Logs/my_vp-ras.log`를 봅니다 (영상 경로가 들어 있으니 공개할 때 주의).

## 개발
- 자체 검증: `python3 -m unittest test_engine`
- 아이디어/계획/구현/리뷰 기록: `idea/`, `plan/`, `impl/`, `review/`
- 에이전트 작업 규칙: [AGENTS.md](AGENTS.md)
