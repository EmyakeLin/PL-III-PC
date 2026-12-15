"""导出林羽的透明立绘和固定机位预览。"""
import argparse
import json
from pathlib import Path
import subprocess

import cairosvg

HERE = Path(__file__).resolve().parent
FPS = 60


def stills():
    subprocess.run(['node', 'idle.mjs'], cwd=HERE, check=True)
    art = (HERE / 'LinYu-Pause.svg').read_bytes()
    cairosvg.svg2png(bytestring=art, scale=2, write_to=str(HERE / 'LinYu-Pause.png'))


def movie(output):
    script = """
      import { duration, preview } from './idle.mjs'
      const fps = Number(process.argv[1])
      for (let i=0; i<duration*fps; ++i) console.log(JSON.stringify(preview(i/fps)))
    """
    draw = ['node', '--input-type=module', '-e', script, str(FPS)]
    encode = [
        'ffmpeg', '-v', 'error', '-y', '-f', 'image2pipe', '-framerate', str(FPS),
        '-vcodec', 'png', '-i', 'pipe:0', '-c:v', 'libx264', '-crf', '14',
        '-pix_fmt', 'yuv420p', '-movflags', '+faststart', str(output),
    ]
    with subprocess.Popen(draw, cwd=HERE, stdout=subprocess.PIPE) as node:
        with subprocess.Popen(encode, stdin=subprocess.PIPE) as video:
            for i, line in enumerate(node.stdout, 1):
                svg = json.loads(line).encode()
                video.stdin.write(cairosvg.svg2png(bytestring=svg))
                if i % FPS == 0:
                    print(i, flush=True)
    if node.returncode or video.returncode:
        raise RuntimeError('短片生成失败')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--movie', type=Path, help='同时输出八秒循环短片')
    args = parser.parse_args()
    stills()
    if args.movie:
        movie(args.movie)
