"""林羽 05。两台相机从同一组矢量画面取景，按 60 fps 输出。"""
import argparse
import json
from pathlib import Path
import re
import subprocess

import cairosvg

HERE = Path(__file__).resolve().parent
SCRIPT = """
import { duration, frame, contact } from './scene.mjs'
const shot = process.argv[1]
const draw = (t, lens) => console.log(JSON.stringify(frame(t, lens)))
if (shot === 'stills') {
  draw(contact+.1, 'full')
  draw(.84, 'face')
  draw(contact+.1, 'face')
} else {
  for (let i = 0; i < duration*60; i++) draw(i/60, shot)
}
"""


def frames(shot):
    with subprocess.Popen(['node', '--input-type=module', '-e', SCRIPT, shot],
                          cwd=HERE, stdout=subprocess.PIPE) as node:
        for line in node.stdout:
            yield json.loads(line)
        if node.wait():
            raise RuntimeError('矢量画面生成失败')


def movie(output, shot):
    command = [
        'ffmpeg', '-v', 'error', '-y', '-f', 'image2pipe', '-framerate', '60',
        '-vcodec', 'png', '-i', 'pipe:0', '-c:v', 'libx264', '-crf', '14',
        '-preset', 'fast', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', str(output),
    ]
    with subprocess.Popen(command, stdin=subprocess.PIPE) as video:
        for i, svg in enumerate(frames(shot), start=1):
            video.stdin.write(cairosvg.svg2png(bytestring=svg.encode()))
            if i % 60 == 0:
                print(shot, i, flush=True)
    if video.returncode:
        raise RuntimeError('FFmpeg 编码失败')


def stills():
    guard, gaze, turn = frames('stills')
    (HERE / 'LinYu-Guard.svg').write_text(guard + '\n', encoding='utf-8', newline='\n')
    cairosvg.svg2png(bytestring=guard.encode(), write_to=str(HERE / 'LinYu-Guard.png'))
    strip = '<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="540">'
    for i, svg in enumerate((gaze, turn)):
        viewport = f'x="{i*640}" width="640" height="540" overflow="hidden"'
        svg = svg.replace('width="1920" height="1080"', viewport)
        if i == 0:
            (HERE / 'LinYu-Gaze.svg').write_text(svg + '\n', encoding='utf-8', newline='\n')
        strip += re.sub(r'(id="|href="#|url\(#)', rf'\g<1>f{i}_', svg)
    strip += '<path d="M640 0V540" stroke="#fff" stroke-width="2"/></svg>'
    cairosvg.svg2png(bytestring=strip.encode(), write_to=str(HERE / 'LinYu-Turn.png'))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--movie', type=Path, help='导出 1080p 短片')
    parser.add_argument('--close', action='store_true', help='固定焦距跟随转头')
    args = parser.parse_args()
    if args.movie:
        movie(args.movie, 'close' if args.close else 'full')
    else:
        stills()
