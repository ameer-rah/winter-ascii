#!/usr/bin/env python3

import os
import subprocess
import sys

os.environ["SDL_VIDEODRIVER"] = "dummy"
import pygame

import winter_hd as w

SECONDS = float(sys.argv[1]) if len(sys.argv) > 1 else 25
FPS = 30

pygame.init()
font = pygame.font.SysFont("menlo,dejavusansmono,consolas,couriernew,monospace", 10, bold=True)
cw, ch = font.size("@")
atlas = w.make_atlas(font, cw, ch)
scene = w.Scene(aspect=ch / cw)
width, height = w.COLS * cw, w.ROWS * ch

ffmpeg = subprocess.Popen(
    ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
     "-s", f"{width}x{height}", "-r", str(FPS), "-i", "-",
     "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2", "-c:v", "libx264", "-pix_fmt", "yuv420p",
     "-crf", "20", "-movflags", "+faststart", "demo.mp4"],
    stdin=subprocess.PIPE)
assert ffmpeg.stdin is not None
for i in range(int(SECONDS * FPS)):
    idx, disp = scene.frame(i / FPS)
    ffmpeg.stdin.write(w.to_pixels(atlas, idx, disp).tobytes())
ffmpeg.stdin.close()
ffmpeg.wait()

# smaller gif for embedding straight in the README
subprocess.run(
    ["ffmpeg", "-y", "-loglevel", "error", "-i", "demo.mp4", "-vf",
     "fps=10,scale=700:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=64[p];[b][p]paletteuse",
     "demo.gif"], check=True)
print("wrote demo.mp4 and demo.gif")
