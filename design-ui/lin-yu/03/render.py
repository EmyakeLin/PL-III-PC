"""用 Node 生成矢量画面，用 CairoSVG 和 FFmpeg 离线输出动画。"""
import argparse
import json
import re
import subprocess
from pathlib import Path

import cairosvg


HERE = Path(__file__).resolve().parent
FPS = 60


def frames(close):
    script = """
        import { duration, frame } from './motion.mjs'
        const fps = Number(process.argv[1])
        for (let i = 0; i < duration * fps; ++i) console.log(JSON.stringify(frame(i / fps, process.argv[2] === "close")))
    """
    command = ["node", "--input-type=module", "-e", script, str(FPS), "close" if close else "full"]
    with subprocess.Popen(command, cwd=HERE, stdout=subprocess.PIPE) as node:
        for line in node.stdout:
            yield json.loads(line)
        if node.wait():
            raise RuntimeError("Node 生成画面失败")


def movie(output, close):
    command = [
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
        "-f", "image2pipe", "-framerate", str(FPS), "-vcodec", "png", "-i", "pipe:0",
        "-c:v", "libx264", "-crf", "14", "-preset", "fast", "-pix_fmt", "yuv420p",
        "-movflags", "+faststart", str(output),
    ]
    with subprocess.Popen(command, stdin=subprocess.PIPE) as video:
        for i, svg in enumerate(frames(close)):
            video.stdin.write(cairosvg.svg2png(bytestring=svg.encode("utf-8")))
            if (i + 1) % FPS == 0:
                print(f"{i + 1} frames", flush=True)
    if video.returncode:
        raise RuntimeError("FFmpeg 编码失败")


def face_strip():
    """从同一段运动里取四个时刻，依头部锚点等大排列。"""
    panels = []
    for i, svg in enumerate(frames(False)):
        if i not in (0, 75, 159, 208):
            continue
        x, y = map(float, re.search(r'id="head" transform="translate\(([\d.]+) ([\d.]+)', svg).groups())
        left = len(panels) * 419
        viewport = f'width="419" height="340" x="{left}" viewBox="{x - 258} {y - 187} 554 450" overflow="hidden"'
        svg = re.sub(r'width="1920" height="1080" viewBox="[^"]+"', viewport, svg)
        # 眼睛、衣袖的裁切路径随时间变化，引用只在自己的画格内生效。
        svg = re.sub(r'(id="|href="#|url\(#)', rf'\g<1>f{i}_', svg)
        border = f'<rect fill="white" x="{left - 1}" width="2" height="340"/>' if left else ""
        panels.append(svg + border)
    strip = '<svg xmlns="http://www.w3.org/2000/svg" width="1676" height="340">' + "".join(panels) + "</svg>"
    cairosvg.svg2png(bytestring=strip.encode("utf-8"), write_to=str(HERE / "LinYu-Faces.png"))


def drawings():
    subprocess.run(["node", "portraits.mjs", "--draw"], cwd=HERE, check=True)
    for pose in ["Pause", "Gaze", "Leap", "Duet"]:
        f = HERE / f"LinYu-{pose}.svg"
        cairosvg.svg2png(url=str(f), write_to=str(f.with_suffix(".png")),
                        scale=1 if pose == "Duet" else 2)
    cairosvg.svg2png(url=str(HERE / "LinYu-Duet.svg"),
                    write_to=str(HERE / "LinYu-Study.png"), output_width=1620)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--movie", type=Path, help="导出 1080p MP4")
    parser.add_argument("--close", action="store_true", help="用固定焦距跟拍脸部")
    args = parser.parse_args()
    if args.movie:
        movie(args.movie, args.close)
    else:
        drawings()
        face_strip()
