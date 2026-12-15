"""林羽 06。用同一段转头生成三视角对照、全身和近景短片。"""
import argparse
import json
from pathlib import Path
import re
import subprocess

import cairosvg

HERE = Path(__file__).resolve().parent
SCRIPT = """
import { duration, frame } from './scene.mjs'
const shot = process.argv[1]
const draw = (i, lens) => console.log(JSON.stringify(frame(i/60,lens)))
if (shot === 'stills') {
  draw(123, 'full')
  for (const i of [51,72,123]) draw(i,'face')
} else {
  for (let i = 0; i < duration*60; i++) draw(i,shot)
}
"""


def frames(shot):
    with subprocess.Popen(['node', '--input-type=module', '-e', SCRIPT, shot],
                          cwd=HERE, stdout=subprocess.PIPE) as node:
        for line in node.stdout:
            yield json.loads(line)
        if node.wait():
            raise RuntimeError('矢量画面生成失败')


def portraits(views):
    """每个取景框有独立的渐变和裁切引用，保持统一比例。"""
    width, height = 640, 540
    sheet = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{len(views)*width}" height="{height}">']
    for i, svg in enumerate(views):
        viewport = f'x="{i*width}" width="{width}" height="{height}" overflow="hidden"'
        cell = svg.replace('width="1920" height="1080"', viewport)
        sheet.append(re.sub(r'(id="|href="#|url\(#)', rf'\g<1>f{i}_', cell))
    for i in range(1, len(views)):
        sheet.append(f'<path d="M{i*width} 0V{height}" stroke="white" stroke-width="2"/>')
    return ''.join(sheet) + '</svg>'


def stills():
    guard, *views = frames('stills')
    for name, source in [('Guard', guard), ('Gaze', views[0]), ('Profile', views[-1])]:
        if name != 'Guard':
            source = source.replace('width="1920"', 'width="1280"', 1)
        (HERE / f'LinYu-{name}.svg').write_text(source + '\n', encoding='utf-8', newline='\n')
    for name, source in [('Guard', guard), ('Turn', portraits(views))]:
        cairosvg.svg2png(bytestring=source.encode(), write_to=str(HERE / f'LinYu-{name}.png'))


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


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--movie', type=Path, help='导出 1080p 短片')
    parser.add_argument('--close', action='store_true', help='跟拍转头')
    args = parser.parse_args()
    if args.movie:
        movie(args.movie, 'close' if args.close else 'full')
    else:
        stills()
