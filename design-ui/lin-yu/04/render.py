"""林羽 04。用同一段矢量画面输出静帧、眼神对照和 60 帧短片。"""
import argparse
import json
from pathlib import Path
import re
import subprocess

import cairosvg

HERE = Path(__file__).resolve().parent
FPS = 60
SCRIPT = """
import { duration, frame, contact, standingDuration, standingFrame } from './scene.mjs'
const [mode, fps] = process.argv.slice(1)
if (mode === 'proof') {
    const guard = frame(contact + .1)
    for (const svg of [guard, standingFrame(0), standingFrame(1)]) console.log(JSON.stringify(svg))
} else {
    const [seconds, draw] = mode === 'standing' ? [standingDuration, standingFrame] : [duration, frame]
    for (let i=0; i<seconds*fps; i++) console.log(JSON.stringify(draw(i/fps)))
}
"""


def frames(mode):
    command = ['node', '--input-type=module', '-e', SCRIPT, mode, str(FPS)]
    with subprocess.Popen(command, cwd=HERE, stdout=subprocess.PIPE) as node:
        for line in node.stdout:
            yield json.loads(line)
        if node.wait():
            raise RuntimeError('Node 生成画面失败')


def movie(output, standing):
    command = [
        'ffmpeg', '-hide_banner', '-loglevel', 'error', '-y',
        '-f', 'image2pipe', '-framerate', str(FPS), '-vcodec', 'png', '-i', 'pipe:0',
        '-c:v', 'libx264', '-crf', '14', '-preset', 'fast', '-pix_fmt', 'yuv420p',
        '-movflags', '+faststart', str(output),
    ]
    with subprocess.Popen(command, stdin=subprocess.PIPE) as video:
        for i, svg in enumerate(frames('standing' if standing else 'motion')):
            video.stdin.write(cairosvg.svg2png(bytestring=svg.encode()))
            if (i+1) % FPS == 0:
                print(f'{i+1} frames', flush=True)
    if video.returncode:
        raise RuntimeError('FFmpeg 编码失败')


def proofs():
    guard, closed, opened = frames('proof')
    (HERE / 'LinYu-Guard.svg').write_text(guard + '\n', encoding='utf-8', newline='\n')
    cairosvg.svg2png(bytestring=guard.encode(), write_to=str(HERE / 'LinYu-Guard.png'))

    # 原站姿用相同取景框，只改变眼睛。隔开两个画格内的 SVG 引用。
    panels = []
    for i, svg in enumerate((closed, opened)):
        viewport = f'x="{i*640}" width="640" height="520" viewBox="147 -37 554 450" overflow="hidden"'
        svg = re.sub(r'width="1920" height="1080" viewBox="[^"]+"', viewport, svg)
        panels.append(re.sub(r'(id="|href="#|url\(#)', rf'\g<1>panel{i}_', svg))
    sheet = '<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="520">' + ''.join(panels)
    sheet += '<path stroke="white" stroke-width="2" d="M640 0V520"/></svg>'
    cairosvg.svg2png(bytestring=sheet.encode(), write_to=str(HERE / 'LinYu-Standing.png'))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--movie', type=Path, help='导出 1080p MP4')
    parser.add_argument('--standing', action='store_true', help='固定原站姿，只看睁眼和闭眼')
    args = parser.parse_args()
    if args.movie:
        movie(args.movie, args.standing)
    else:
        proofs()
