"""用 Node 生成矢量画面，用 CairoSVG 和 FFmpeg 离线输出动画。"""
import argparse
import json
import re
import subprocess
from pathlib import Path

import cairosvg


HERE = Path(__file__).resolve().parent
FPS = 60


def frames(close, standing=False):
    script = """
        import { duration, frame, standingDuration, standingFrame } from './motion.mjs'
        const fps = Number(process.argv[1])
        const [seconds, draw] = process.argv[2] === "standing" ? [standingDuration, standingFrame] : [duration, frame]
        for (let i = 0; i < seconds * fps; ++i) console.log(JSON.stringify(draw(i / fps, process.argv[2] === "close")))
    """
    shot = "standing" if standing else "close" if close else "full"
    command = ["node", "--input-type=module", "-e", script, str(FPS), shot]
    with subprocess.Popen(command, cwd=HERE, stdout=subprocess.PIPE) as node:
        for line in node.stdout:
            yield json.loads(line)
        if node.wait():
            raise RuntimeError("Node 生成画面失败")


def movie(output, close, standing):
    command = [
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
        "-f", "image2pipe", "-framerate", str(FPS), "-vcodec", "png", "-i", "pipe:0",
        "-c:v", "libx264", "-crf", "14", "-preset", "fast", "-pix_fmt", "yuv420p",
        "-movflags", "+faststart", str(output),
    ]
    with subprocess.Popen(command, stdin=subprocess.PIPE) as video:
        for i, svg in enumerate(frames(close, standing)):
            video.stdin.write(cairosvg.svg2png(bytestring=svg.encode("utf-8")))
            if (i + 1) % FPS == 0:
                print(f"{i + 1} frames", flush=True)
    if video.returncode:
        raise RuntimeError("FFmpeg 编码失败")


def face_strip(standing=False):
    """按头部锚点等大排列，固定站姿对照开合，动态镜头对照四个姿势。"""
    picks = (0, 75) if standing else (0, 75, 159, 208)
    w, h = (640, 520) if standing else (419, 340)
    name = "LinYu-Standing.png" if standing else "LinYu-Faces.png"
    panels = []
    for i, svg in enumerate(frames(False, standing)):
        if i not in picks:
            continue
        x, y = map(float, re.search(r'id="head" transform="translate\(([\d.]+) ([\d.]+)', svg).groups())
        left = len(panels) * w
        viewport = f'width="{w}" height="{h}" x="{left}" viewBox="{x - 258} {y - 187} 554 450" overflow="hidden"'
        svg = re.sub(r'width="\d+" height="1080" viewBox="[^"]+"', viewport, svg)
        # 眼睛、衣袖的裁切路径随时间变化，引用只在自己的画格内生效。
        svg = re.sub(r'(id="|href="#|url\(#)', rf'\g<1>f{i}_', svg)
        border = f'<rect fill="white" x="{left - 1}" width="2" height="{h}"/>' if left else ""
        panels.append(svg + border)
    strip = f'<svg xmlns="http://www.w3.org/2000/svg" width="{w * len(picks)}" height="{h}">' + "".join(panels) + "</svg>"
    cairosvg.svg2png(bytestring=strip.encode("utf-8"), write_to=str(HERE / name))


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
    shot = parser.add_mutually_exclusive_group()
    shot.add_argument("--standing", action="store_true", help="固定站姿，只看眼睑开合")
    shot.add_argument("--close", action="store_true", help="用固定焦距跟拍脸部")
    args = parser.parse_args()
    if args.movie:
        movie(args.movie, args.close, args.standing)
    else:
        drawings()
        face_strip()
        face_strip(standing=True)
