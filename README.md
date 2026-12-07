# mediapipe-music-agent
基于物理智能创新设计课程学习的LLM Agent，制作一个小程序关于个性化定制音乐，打开摄像头通过表情识别定基调，通过手势打节拍，然后自己选择喜欢的乐器进行生成。

用中文描述音乐意境，和智能体确认方案，再由本地 MIDI MCP 编曲并生成混音 WAV。试听后，可以用 MediaPipe 打四拍改变速度，对照播放原版与手势版。

## 在线体验

**[打开 MediaPipe 音乐共创智能体](https://mediapipe-music-agent.streamlit.app/)**

示例音乐和手势打拍可以直接体验。生成新曲时，在应用侧栏填写你自己的 CloseAI API Key。

## 本地启动

在项目目录用 Python 3.11 运行：

```bash
python3.11 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m streamlit run app.py --server.address 127.0.0.1 --server.port 8505
```

在 Chrome 打开 [本地应用](http://127.0.0.1:8505)。

- 点「用示例音乐试打拍」可以直接使用附带小样。
- 「用表情开始」在浏览器采集连续 8 秒面部动作，实时显示轮廓和嘴角弧度，并建议歌曲基调。然后用手打四拍决定 BPM，分别选择主旋律、和弦伴奏、低音贝斯和鼓组，再点「生成我的音乐」。伴奏、贝斯和鼓组可以关闭，鼓点和贝斯的律动可以手动指定。乐器使用本地合成音色。CloseAI 只接收选定的音乐参数和你填写的偏好。
- 要写自己的音乐，在左栏填写 CloseAI API Key，在聊天框描述意境，确认方案后等待合成。内置 MIDI MCP 会自动连接。MIDI 文件保存在项目的 `midi-output/` 目录。
- 在生成结果旁点「用手势调整节奏」，也可以在聊天框输入「跟我打拍」。点「跟我打四拍」并允许摄像头访问，均匀向下挥手并回弹四次，再点「应用节奏」。
- MediaPipe 的浏览器脚本、WASM 和手部模型需要联网加载。视频帧由浏览器处理，页面只把检测出的 BPM 回传给本地服务。

## 可选音乐库

纯音频相似度检索使用 [MERT-v2-FullSong](https://huggingface.co/m-a-p/MERT-v2-FullSong)。安装 `torch==2.6.0 torchaudio==2.6.0 transformers==4.53.2 soundfile`，将模型文件放到 `models/mert-v2-fullsong/`，或启动时用 `MERT_MODEL_DIR` 指向已下载模型。默认从项目的 `datasets/gtzan_audio/` 读取 WAV 曲库。仅在可信的本机环境中，可设置 `MUSIC_AGENT_LOCAL_PATH_INPUTS=1` 后在侧栏填写自定义路径。模型权重和外部曲库不随程序分发。

本地 MIDI 服务基于 [daw-midi-generator-mcp](https://github.com/s2d01/daw-midi-generator-mcp)，随附其许可证。
