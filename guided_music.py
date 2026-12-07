import json
import re

import numpy as np


def plan_arrangement(client, model, choices):
    """Ask the model for parameters that the bundled MIDI tools can play."""
    response = client.chat.completions.create(
        model=model,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": (
                "根据用户选定的基调、速度、乐器和偏好，设计一段连贯的小样。"
                "返回一个 JSON 对象，字段为 title（中文短标题）、key（单个音名 A 到 G，可用 #）、"
                "scale（major/minor/pentatonic）、chords（1 到 8 个和弦，如 C、Am、F#、G7）、"
                "bass（steady/syncopated/walking）、drums（house/techno/trap）。"
                "让和弦与主音和音阶协调。速度和是否加鼓由用户选择，程序会严格采用。"
            )},
            {"role": "user", "content": json.dumps(choices, ensure_ascii=False)},
        ],
    )
    plan = json.loads(response.choices[0].message.content)
    key = plan.get("key", "")
    chords = plan.get("chords")
    if (
        not isinstance(key, str) or not re.fullmatch(r"[A-G]#?", key)
        or not isinstance(chords, list) or not 1 <= len(chords) <= 8
        or any(not isinstance(chord, str) or not re.fullmatch(r"[A-G]#?(?:m7?|7)?", chord) for chord in chords)
        or plan.get("scale") not in ("major", "minor", "pentatonic")
        or plan.get("bass") not in ("steady", "syncopated", "walking")
        or (choices["drums"] and plan.get("drums") not in ("house", "techno", "trap"))
    ):
        raise ValueError("AI 返回的编曲参数无法播放，请再试一次。")
    return plan


def arrangement_parts(plan, choices):
    timing = {"tempo": choices["bpm"], "bars": 8}
    parts = [("generate_melody", {"key": plan["key"], "scale": plan["scale"]}, choices["lead"])]
    if choices["backing"] != "无":
        parts.append(("generate_chord_progression", {"key": plan["key"], "progression": plan["chords"]}, choices["backing"]))
    bass = choices.get("bass", "圆润贝斯")
    if bass != "无":
        pattern = {"平稳": "steady", "切分": "syncopated", "行进": "walking"}.get(choices.get("bass_pattern"), plan["bass"])
        parts.append(("generate_bass_line", {"key": plan["key"], "pattern": pattern}, bass))
    if choices["drums"]:
        pattern = {"House": "house", "Techno": "techno", "Trap": "trap"}.get(choices.get("drum_pattern"), plan["drums"])
        parts.append(("generate_drum_pattern", {"pattern_type": pattern}, choices.get("drum_kit", "原声鼓")))
    return [(tool, {**timing, **params}, timbre) for tool, params, timbre in parts]


def synth_note(note, length, sample_rate, timbre):
    t = np.arange(length, dtype=np.float32) / sample_rate
    frequency = 440 * 2 ** ((note - 69) / 12)
    phase = 2 * np.pi * frequency * t
    if timbre in {"鼓", "原声鼓", "电子鼓", "轻打击乐"}:
        noise = np.random.default_rng(note).uniform(-1, 1, length)
        if timbre == "轻打击乐":
            return (.6 * noise + .4 * np.sin(2 * np.pi * (220 + note * 8) * t)) * np.exp(-55 * t)
        if timbre == "电子鼓":
            pitch = 38 if note <= 36 else 185 + 10 * (note - 37)
            pulse = np.sin(2 * np.pi * (pitch * t + 2.8 * (1 - np.exp(-24 * t))))
            noise_share = .07 if note <= 36 else (.60 if note <= 40 else .9)
            return ((1 - noise_share) * pulse + noise_share * noise) * np.exp(-(11 if note <= 36 else 30) * t)
        if note <= 36:
            return np.sin(2 * np.pi * (42 * t + 2 * (1 - np.exp(-32 * t)))) * np.exp(-15 * t)
        if note <= 40:
            return (.72 * noise + .28 * np.sin(2 * np.pi * 165 * t)) * np.exp(-24 * t)
        return noise * np.exp(-43 * t)

    harmonics, attack, decay = {
        "钢琴": ((1, .30, .12), .008, 3.0),
        "长笛": ((1, .065, .012), .045, .25),
        "拨弦": ((1, .50, .24, .12), .006, 8.0),
        "暖弦乐": ((1, .48, .28, .18), .13, .22),
        "合成器": ((1, .54, .35, .26, .17), .025, .65),
        "贝斯": ((1, .13, .04), .012, 1.9),
        "电钢琴": ((1, .09, .19, .11), .012, 2.5),
        "木琴": ((1, .02, .41, .04, .17), .003, 12.0),
        "钟琴": ((1, .04, .14, .43, .18), .004, 2.1),
        "单簧管": ((1, .02, .42, .02, .16), .06, .4),
        "小提琴": ((1, .63, .47, .3, .19), .075, .3),
        "风琴": ((1, .55, .28, .22, .18, .09), .017, .06),
        "木吉他": ((1, .36, .23, .16, .19), .008, 5.5),
        "空气铺底": ((1, .32, .06), .24, .09),
        "圆润贝斯": ((1, .13, .04), .012, 1.9),
        "低音提琴": ((1, .23, .21, .09), .055, 2.2),
        "拨弦贝斯": ((1, .43, .19, .13), .006, 5.2),
        "合成低音": ((1, .51, .29, .24, .13), .02, .45),
    }[timbre]
    if timbre in {"暖弦乐", "小提琴", "空气铺底"}:
        phase = phase + .23 * np.sin(2 * np.pi * 5.1 * t)
    signal = sum(weight * np.sin(index * phase) for index, weight in enumerate(harmonics, 1)
                 if index * frequency < sample_rate / 2)
    envelope = np.minimum(1, t / attack) * np.exp(-decay * t)
    envelope *= np.minimum(1, (t[-1] - t) / .025)
    return signal * envelope / sum(harmonics)
