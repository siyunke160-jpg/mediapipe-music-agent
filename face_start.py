import streamlit as st


face_component = st.components.v2.component(
    "composer_face_start",
    html="""
        <button type="button" data-start>用表情开始</button>
        <button type="button" data-stop hidden>停止</button>
        <p role="status" aria-live="polite"></p>
        <progress max="8" value="0" aria-label="表情采集进度" hidden></progress>
        <p data-metrics hidden></p>
        <div data-preview hidden>
            <video autoplay muted playsinline></video>
            <canvas aria-hidden="true"></canvas>
        </div>
    """,
    css="""
        button { padding: .45rem .75rem; border: 1px solid currentColor;
                 border-radius: .5rem; background: transparent; color: inherit; cursor: pointer; }
        p { margin: .4rem 0; }
        [data-preview] { position: relative; width: min(420px, 100%); overflow: hidden;
                         border-radius: .7rem; margin: .5rem 0; }
        video, canvas { display: block; width: 100%; transform: scaleX(-1); }
        canvas { position: absolute; inset: 0; height: 100%; }
        progress { width: min(420px, 100%); }
    """,
    js=r"""
        const base = "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.22-rc.20250304";
        const model = "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task";

        function summarize(samples) {
          const median = key => samples.map(sample => sample[key]).sort((a, b) => a - b)[Math.floor(samples.length / 2)];
          const arc = median("arc"), smile = median("smile"), brow = median("brow"), jaw = median("jaw");
          const kind = (arc >= .055 && smile >= .24) || smile >= .45 ? "smile"
            : brow >= .38 && jaw >= .16 ? "lift"
            : arc <= -.035 && smile < .18 ? "downturn" : "subtle";
          return { kind, arc, smile, brow };
        }

        function mouthArc(points, width, height) {
          const [left, right, upper, lower] = [61, 291, 13, 14].map(index => points[index]);
          const dx = (right.x - left.x) * width;
          const dy = (right.y - left.y) * height;
          const cx = (upper.x + lower.x - left.x - right.x) * width / 2;
          const cy = (upper.y + lower.y - left.y - right.y) * height / 2;
          return (dx * cy - dy * cx) * Math.sign(dx) / Math.max(1, dx * dx + dy * dy);
        }

        export default function({ parentElement, setStateValue }) {
          const start = parentElement.querySelector("[data-start]");
          const stop = parentElement.querySelector("[data-stop]");
          const video = parentElement.querySelector("video");
          const preview = parentElement.querySelector("[data-preview]");
          const canvas = parentElement.querySelector("canvas");
          const context = canvas.getContext("2d");
          const progress = parentElement.querySelector("progress");
          const metrics = parentElement.querySelector("[data-metrics]");
          const status = parentElement.querySelector("p");
          let stream, detector, frame;
          let run = 0;

          function release() {
            run += 1;
            cancelAnimationFrame(frame);
            stream?.getTracks().forEach(track => track.stop());
            detector?.close();
            stream = detector = undefined;
            video.srcObject = null;
            preview.hidden = stop.hidden = progress.hidden = metrics.hidden = true;
            start.disabled = false;
          }

          stop.onclick = () => {
            release();
            status.textContent = "已停止摄像头。";
          };
          start.onclick = async () => {
            const current = ++run;
            start.disabled = true;
            stop.hidden = false;
            status.textContent = "正在加载表情识别…";
            try {
              const camera = await navigator.mediaDevices.getUserMedia({
                video: { width: { ideal: 480 }, height: { ideal: 360 } },
                audio: false
              });
              if (current !== run) { camera.getTracks().forEach(track => track.stop()); return; }
              stream = camera;
              video.srcObject = stream;
              await video.play();
              if (current !== run) return;
              preview.hidden = false;
              const { FilesetResolver, FaceLandmarker, DrawingUtils } = await import(base + "/+esm");
              const files = await FilesetResolver.forVisionTasks(base + "/wasm");
              const instance = await FaceLandmarker.createFromOptions(files, {
                baseOptions: { modelAssetPath: model },
                runningMode: "VIDEO", numFaces: 1, outputFaceBlendshapes: true
              });
              if (current !== run) { instance.close(); return; }
              detector = instance;
              canvas.width = video.videoWidth;
              canvas.height = video.videoHeight;
              const draw = new DrawingUtils(context);
              const samples = [];
              const started = performance.now();
              let last = 0, lastVideoTime = -1, firstFaceTime = null;
              progress.value = 0;
              progress.hidden = metrics.hidden = false;
              metrics.textContent = "";
              status.textContent = "先把脸对准轮廓，接下来采集 8 秒。";
              function tick(now) {
                if (current !== run) return;
                try {
                  if (now - started > 22000) {
                    release();
                    status.textContent = "没有持续检测到脸，请对准镜头后重试。";
                    return;
                  }
                  if (now - last >= 110 && video.readyState >= 2 && video.currentTime !== lastVideoTime) {
                    last = now;
                    lastVideoTime = video.currentTime;
                    const detection = detector.detectForVideo(video, now);
                    const points = detection.faceLandmarks[0];
                    const categories = detection.faceBlendshapes[0]?.categories;
                    context.clearRect(0, 0, canvas.width, canvas.height);
                    if (!points || !categories?.length) {
                      samples.length = 0;
                      firstFaceTime = null;
                      progress.value = 0;
                      metrics.textContent = "";
                      status.textContent = "请把脸放进画面。";
                    } else {
                      firstFaceTime ??= now;
                      const elapsed = (now - firstFaceTime) / 1000;
                      progress.value = elapsed;
                      draw.drawConnectors(points, FaceLandmarker.FACE_LANDMARKS_FACE_OVAL, {color: "#8ce5ff", lineWidth: 2});
                      draw.drawConnectors(points, FaceLandmarker.FACE_LANDMARKS_LIPS, {color: "#82ffb9", lineWidth: 2});
                      const scores = Object.fromEntries(categories.map(item => [item.categoryName, item.score]));
                      const arc = mouthArc(points, canvas.width, canvas.height);
                      samples.push({
                        arc,
                        smile: ((scores.mouthSmileLeft ?? 0) + (scores.mouthSmileRight ?? 0)) / 2,
                        brow: scores.browInnerUp ?? 0,
                        jaw: scores.jawOpen ?? 0
                      });
                      const percent = Math.round(100 * arc);
                      metrics.textContent = "嘴角弧度 " + (percent > 0 ? "+" : "") + percent
                        + "% · 笑容动作 " + Math.round(100 * samples.at(-1).smile) + "%";
                      const phase = elapsed < 2 ? "定位面部" : elapsed < 6 ? "追踪嘴角与眉眼" : "汇总表情线索";
                      status.textContent = phase + " · " + Math.min(elapsed, 8).toFixed(1) + " / 8 秒";
                      if (elapsed >= 8 && samples.length >= 24) {
                        const cue = summarize(samples);
                        release();
                        setStateValue("cue", { ...cue, id: Date.now() });
                        return;
                      }
                    }
                  }
                  frame = requestAnimationFrame(tick);
                } catch (error) {
                  release();
                  status.textContent = "表情识别失败：" + error.message;
                }
              }
              frame = requestAnimationFrame(tick);
            } catch (error) {
              if (current !== run) return;
              release();
              status.textContent = "摄像头或模型加载失败：" + error.message;
            }
          };
          return release;
        }
    """,
)


MOODS = {
    "明亮轻盈": "清亮和弦、轻巧旋律、律动适中",
    "活泼跳跃": "鲜明节奏、短促动机、较有弹性的贝斯",
    "安静留白": "柔和音符、舒缓速度、减少鼓点和织体密度",
    "深沉电影感": "低音铺底、缓慢推进、具有空间感的和声",
}
CUES = {
    "smile": ("检测到笑容动作", "明亮轻盈"),
    "lift": ("检测到抬眉和张嘴动作", "活泼跳跃"),
    "downturn": ("嘴角轮廓略向下", "深沉电影感"),
    "subtle": ("面部动作幅度较小", "安静留白"),
}


LEADS = ["钢琴", "长笛", "拨弦", "合成器", "电钢琴", "木琴", "钟琴", "单簧管", "小提琴", "风琴"]
BACKINGS = ["暖弦乐", "钢琴", "拨弦", "合成器", "电钢琴", "木吉他", "风琴", "空气铺底", "无"]
BASSES = ["圆润贝斯", "低音提琴", "拨弦贝斯", "合成低音", "无"]
DRUM_KITS = ["原声鼓", "电子鼓", "轻打击乐", "无"]


def face_music_setup(hand_component):
    st.subheader("1. 用表情决定基调")
    st.caption("摄像头画面只在浏览器处理。表情动作只用来推荐音乐方向，你可以改成任何风格。")
    result = face_component(key="face_music", default={"cue": None}, on_cue_change=lambda: None)
    cue = result.get("cue") or {}
    label, suggested = CUES.get(cue.get("kind"), ("也可以手动选一个方向", "安静留白"))
    st.caption(f"{label} · 建议「{suggested}」")
    if cue and "arc" in cue:
        st.caption(f"8 秒采集中位值 · 嘴角弧度 {cue['arc']:+.0%} · 笑容动作 {cue['smile']:.0%} · 抬眉 {cue['brow']:.0%}")
    if not cue and not st.checkbox("手动选择基调"):
        return None
    mood = st.selectbox("歌曲基调", list(MOODS), index=list(MOODS).index(suggested), key=f"mood_{cue.get('id', 0)}")
    st.subheader("2. 用手打四拍，定歌曲速度")
    rhythm = hand_component(key="face_creation_beat", default={"bpm": None}, on_bpm_change=lambda: None)
    bpm = rhythm.get("bpm")
    if st.checkbox("手动设置速度"):
        bpm = st.slider("速度 BPM", 45, 180, value=int(bpm or 72))
    if not bpm:
        return None
    st.success(f"这首曲子会使用 {bpm} BPM")
    st.subheader("3. 选乐器并合成")
    with st.form("face_creation_instruments"):
        left, right = st.columns(2)
        lead = left.selectbox("主旋律", LEADS)
        backing = right.selectbox("和弦伴奏", BACKINGS)
        bass = left.selectbox("低音贝斯", BASSES)
        drum_kit = right.selectbox("鼓组", DRUM_KITS, index=0 if mood in ("明亮轻盈", "活泼跳跃") else 3)
        bass_pattern = left.selectbox("贝斯怎么弹", ["AI 决定", "平稳", "切分", "行进"])
        drum_pattern = right.selectbox("鼓点律动", ["AI 决定", "House", "Techno", "Trap"])
        detail = st.text_input("给 AI 的额外灵感", placeholder="例如：雨后夜路、轻爵士、留一点空白（选填）")
        if st.form_submit_button("生成我的音乐", type="primary"):
            return dict(mood=mood, direction=MOODS[mood], bpm=int(bpm), lead=lead,
                        backing=backing, bass=bass, drum_kit=drum_kit,
                        drums=drum_kit != "无", bass_pattern=bass_pattern,
                        drum_pattern=drum_pattern, detail=detail.strip())
    return None
