#!/usr/bin/python3
import argparse
import os
import re

import cv2


def natural_sort_key(value):
    """Sort numbered image names naturally: img2 before img10."""
    return [
        int(text) if text.isdigit() else text.lower()
        for text in re.split(r"(\d+)", value)
    ]


def create_video_from_images(input_folder, output_file, fps=24):
    images = [
        image
        for image in os.listdir(input_folder)
        if image.lower().endswith((".png", ".jpg", ".jpeg", ".bmp"))
    ]
    if not images:
        print(f"错误: 在文件夹 '{input_folder}' 中未找到图片文件")
        return

    images.sort(key=natural_sort_key)
    first_image_path = os.path.join(input_folder, images[0])
    frame = cv2.imread(first_image_path)
    if frame is None:
        print(f"错误: 无法读取图片 '{first_image_path}'")
        return

    height, width, _ = frame.shape
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    video_writer = cv2.VideoWriter(output_file, fourcc, fps, (width, height))

    print(f"开始创建视频: {output_file}")
    print(f"分辨率: {width}x{height}, 帧率: {fps} FPS")
    print(f"图片数量: {len(images)}")
    for index, image in enumerate(images):
        image_path = os.path.join(input_folder, image)
        frame = cv2.imread(image_path)
        if frame is None:
            print(f"警告: 无法读取图片 '{image_path}' - 跳过")
            continue
        if frame.shape[1] != width or frame.shape[0] != height:
            frame = cv2.resize(frame, (width, height))
        video_writer.write(frame)
        if (index + 1) % 10 == 0 or (index + 1) == len(images):
            print(f"已处理 {index + 1}/{len(images)} 张图片")

    video_writer.release()
    print(f"视频创建完成: {output_file}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="将图片合成为 MP4 视频")
    parser.add_argument("-in", "--input", required=True, help="包含图片的文件夹路径")
    parser.add_argument("-out", "--output", required=True, help="输出视频文件名（.mp4）")
    parser.add_argument("--fps", type=int, default=24, help="视频帧率（默认 24）")
    args = parser.parse_args()
    create_video_from_images(args.input, args.output, args.fps)
