#!/usr/bin/env python
# -*- coding: UTF-8 -*-
'''
@Project ：03_Python_Project
@File    ：nvidia_monitor.py
@IDE     ：PyCharm
@Author  ：Sundlaugin
@Date    ：7/24/2025 2:37 PM
'''
import pynvml
import matplotlib.pyplot as plt
import matplotlib.animation as animation
import matplotlib.colors as mcolors
import numpy as np
import argparse
import os
import subprocess
import signal
import sys
import time  # 添加缺失的time模块导入
from datetime import datetime

class GPUMonitor:
    def __init__(self):
        # 命令行参数
        self.args = self.parse_args()

        # 配置参数
        self.num_gpus = self.args.gpu_count
        self.output_dir = self.args.output_dir
        self.save_interval = self.args.save_interval
        self.create_video = self.args.create_video
        self.video_name = self.args.video_name
        self.video_fps = self.args.video_fps

        # 初始化
        self.create_output_dir()
        self.init_nvml()
        self.register_signal_handlers()

        # 绘图设置
        self.start_time = time.time()
        self.last_save_time = self.start_time
        self.frame_counter = 0
        self.all_saved_images = []
        self.timestamps = {i: np.array([]) for i in range(self.num_gpus)}
        self.utilizations = {i: np.array([]) for i in range(self.num_gpus)}

        # 初始化图形
        self.init_plot()

    def parse_args(self):
        """解析命令行参数"""
        parser = argparse.ArgumentParser(description='Advanced Multi-GPU Utilization Monitor')
        parser.add_argument('--gpu-count', type=int, default=8,
                           help='Number of GPUs to monitor (default: 8)')
        parser.add_argument('--save-interval', type=int, default=60,
                           help='Image save interval in seconds (default: 60)')
        parser.add_argument('--output-dir', type=str, default='gpu_monitor_output',
                           help='Output directory for images and video (default: gpu_monitor_output)')
        parser.add_argument('--create-video', action='store_true',
                           help='Generate MP4 video after completion')
        parser.add_argument('--video-name', type=str, default='gpu_utilization',
                           help='Output video filename without extension')
        parser.add_argument('--video-fps', type=int, default=15,
                           help='Video frames per second (default: 15)')
        return parser.parse_args()

    def create_output_dir(self):
        """创建输出目录"""
        os.makedirs(self.output_dir, exist_ok=True)
        print(f"Output directory: {os.path.abspath(self.output_dir)}")

    def init_nvml(self):
        """初始化NVML并验证GPU数量"""
        pynvml.nvmlInit()
        actual_gpus = pynvml.nvmlDeviceGetCount()

        if actual_gpus < self.num_gpus:
            print(f"Warning: System only has {actual_gpus} GPUs, using {actual_gpus} instead of {self.num_gpus}")
            self.num_gpus = actual_gpus
        elif actual_gpus > self.num_gpus:
            print(f"Monitoring {self.num_gpus} of {actual_gpus} GPUs")

        # 获取GPU信息
        self.gpu_handles = []
        self.gpu_names = []
        for i in range(self.num_gpus):
            handle = pynvml.nvmlDeviceGetHandleByIndex(i)
            self.gpu_handles.append(handle)
            name = pynvml.nvmlDeviceGetName(handle)
            self.gpu_names.append(f"GPU{i}: {name}")
            print(f"  GPU {i}: {name}")

    def init_plot(self):
        """初始化图形界面"""
        plt.style.use('dark_background')
        self.fig, self.ax = plt.subplots(figsize=(15, 9))

        # 设置窗口标题
        try:
            plt.get_current_fig_manager().set_window_title('Multi-GPU Utilization Monitor')
        except:
            pass

        # 创建绘图元素
        self.lines = []
        self.annotations = []
        self.fill_regions = []

        # 设置图表格式
        self.ax.set_xlabel('Time (minutes:seconds)')
        self.ax.set_ylabel('GPU Utilization (%)')
        self.ax.set_title('GPU Utilization Over Time')
        self.ax.set_ylim(-5, 105)  # 添加空间放置标签
        self.ax.set_xlim(0, 300)    # 默认显示5分钟

        # 设置网格和时间格式
        self.ax.grid(True, linestyle='--', alpha=0.3)
        self.ax.xaxis.set_major_locator(plt.MultipleLocator(60))  # 每60秒一个刻度
        self.ax.xaxis.set_minor_locator(plt.MultipleLocator(15))

        # 创建动态文本元素
        self.time_label = self.ax.text(0.01, 0.97, 'Starting...', transform=self.ax.transAxes,
                                      fontsize=10, bbox=dict(facecolor='black', alpha=0.8))
        self.status_label = self.ax.text(0.8, 0.97, 'Recording: OFF', transform=self.ax.transAxes,
                                        fontsize=10, bbox=dict(facecolor='red', alpha=0.8))

        # 创建不同颜色的曲线 - 使用新API获取颜色映射
        try:
            # 对于新版本Matplotlib (>=3.7)
            colormap = plt.colormaps['tab10']
        except AttributeError:
            # 对于旧版本Matplotlib
            colormap = plt.cm.get_cmap('tab10', self.num_gpus)

        # 创建GPU曲线
        for i in range(self.num_gpus):
            try:
                color = colormap(i % self.num_gpus)  # 新API方式
            except TypeError:
                color = colormap(i)  # 旧API方式

            line, = self.ax.plot([], [], color=color, linewidth=2.0, alpha=0.9)
            self.lines.append(line)

            # 添加利用率标签
            label = self.ax.text(0, -10, f"GPU{i}: --%", color=color, fontsize=9)
            self.annotations.append(label)
            self.fill_regions.append(None)  # 填充区域引用

        # 添加图例
        self.ax.legend([line for line in self.lines],
                      [f"GPU{i}" for i in range(self.num_gpus)],
                      loc='upper right', ncol=2, framealpha=0.3)

        # 时间戳文本
        current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self.info_label = self.ax.text(0.01, 0.02, f"Start: {current_time}", transform=self.ax.transAxes,
                                      fontsize=9, bbox=dict(facecolor='black', alpha=0.5))

    def register_signal_handlers(self):
        """注册信号处理程序"""
        signal.signal(signal.SIGINT, self.signal_handler)
        signal.signal(signal.SIGTERM, self.signal_handler)

    def signal_handler(self, signum, frame):
        """处理中断信号"""
        print(f"\nInterrupt signal ({signum}) received.")
        self.cleanup_and_exit()

    def update(self, frame):
        """更新图表数据"""
        current_time = time.time()
        elapsed = current_time - self.start_time

        # 更新时间标签
        self.update_labels(elapsed, current_time)

        # 获取所有GPU当前利用率
        for i in range(self.num_gpus):
            util = self.get_gpu_utilization(i)
            self.update_gpu_data(i, util, elapsed)

        # 保存图片
        if self.save_interval > 0 and (current_time - self.last_save_time) >= self.save_interval:
            self.save_image()
            self.last_save_time = current_time

        return [self.time_label, self.status_label] + self.lines + self.annotations

    def update_labels(self, elapsed, current_time):
        """更新标签文本"""
        # 更新顶部时间标签
        minutes, seconds = divmod(elapsed, 60)
        self.time_label.set_text(f"Elapsed: {int(minutes)}:{int(seconds):02d}")

        # 更新状态标签
        time_since_last_save = current_time - self.last_save_time
        time_left = max(0, self.save_interval - time_since_last_save)
        self.status_label.set_text(f"Next save: {int(time_left)}s")
        status_color = 'green' if time_left > 30 else 'orange' if time_left > 10 else 'red'
        self.status_label.set_bbox(dict(facecolor=status_color, alpha=0.8))

        # 更新信息标签
        if self.save_interval > 0 and self.last_save_time > self.start_time:
            minutes, seconds = divmod(self.last_save_time - self.start_time, 60)
            self.info_label.set_text(f"Start: {datetime.fromtimestamp(self.start_time).strftime('%H:%M:%S')} | "
                                    f"Last save: {int(minutes)}:{int(seconds):02d} | "
                                    f"Frames: {self.frame_counter}")

    def get_gpu_utilization(self, gpu_id):
        """获取指定GPU的利用率"""
        try:
            util = pynvml.nvmlDeviceGetUtilizationRates(self.gpu_handles[gpu_id])
            return util.gpu
        except pynvml.NVMLError:
            return -1
        except Exception:
            return -1

    def update_gpu_data(self, gpu_id, util, elapsed):
        """更新单个GPU的数据"""
        # 更新数据点
        if util >= 0:  # 有效数据
            if len(self.timestamps[gpu_id]) > 0:
                # 保留5分钟内的数据
                if elapsed - self.timestamps[gpu_id][0] <= 300:
                    self.timestamps[gpu_id] = np.append(self.timestamps[gpu_id], elapsed)
                    self.utilizations[gpu_id] = np.append(self.utilizations[gpu_id], util)
                else:
                    # 移除最旧的数据点
                    self.timestamps[gpu_id] = np.append(self.timestamps[gpu_id][1:], elapsed)
                    self.utilizations[gpu_id] = np.append(self.utilizations[gpu_id][1:], util)
            else:
                self.timestamps[gpu_id] = np.array([elapsed])
                self.utilizations[gpu_id] = np.array([util])

        # 更新曲线
        if len(self.timestamps[gpu_id]) > 0:
            # 计算相对时间 (5分钟窗口)
            relative_time = self.timestamps[gpu_id] - max(0, elapsed - 300)
            self.lines[gpu_id].set_data(relative_time, self.utilizations[gpu_id])

            # 更新GPU标签
            if util >= 0:
                self.annotations[gpu_id].set_text(f"GPU{gpu_id}: {util}%")
                # 根据位置动态放置标签
                x_pos = relative_time[-1]
                y_pos = util + 3 if util < 95 else util - 5
                self.annotations[gpu_id].set_position((x_pos, y_pos))
                self.annotations[gpu_id].set_color('yellow' if util > 90 else 'white')

    def save_image(self):
        """保存当前图表为图片"""
        self.frame_counter += 1
        timestamp = time.strftime("%Y%m%d_%H%M%S")
        filename = f"gpu_monitor_{timestamp}_{self.frame_counter:04d}.png"
        path = os.path.join(self.output_dir, filename)

        # 临时更新状态标签
        self.status_label.set_text("SAVING...")
        self.status_label.set_bbox(dict(facecolor='yellow', alpha=0.8))

        # 强制立即更新界面
        plt.draw()

        # 保存图片
        self.fig.savefig(path, dpi=120, bbox_inches='tight')
        self.all_saved_images.append(path)
        print(f"Saved frame #{self.frame_counter}: {path}")

        # 恢复状态标签
        self.status_label.set_text(f"Saved! Next in {self.save_interval}s")
        self.status_label.set_bbox(dict(facecolor='green', alpha=0.8))

    def run(self):
        """运行监控循环"""
        print("Starting GPU monitor...")
        print(f"Images will be saved every {self.save_interval} seconds")

        # 创建动画
        self.ani = animation.FuncAnimation(
            self.fig,
            self.update,
            interval=1000,  # 每秒更新一次
            blit=True,
            cache_frame_data=False
        )

        # 设置窗口位置（移除不兼容的wm_geometry调用）
        try:
            manager = plt.get_current_fig_manager()

            # 对于GTK3/Agg后端
            if hasattr(manager, 'window') and hasattr(manager.window, 'set_geometry'):
                manager.window.set_geometry(100, 100, 1500, 900)

            # 对于Qt后端
            elif hasattr(manager, 'window') and hasattr(manager.window, 'setGeometry'):
                manager.window.setGeometry(100, 100, 1500, 900)

            # 对于Tk后端
            elif hasattr(manager, 'window') and hasattr(manager.window, 'wm_geometry'):
                manager.window.wm_geometry("1500x900+100+100")

        except Exception as e:
            print(f"Warning: Could not set window position - {str(e)}")

        try:
            plt.tight_layout()
            plt.subplots_adjust(top=0.92, bottom=0.08, left=0.05, right=0.95)
            plt.show()
        except KeyboardInterrupt:
            print("\nMonitoring interrupted by user.")
        finally:
            self.cleanup_and_exit()

    def cleanup_and_exit(self):
        """清理资源并退出"""
        print("Cleaning up resources...")

        if not self.gpu_handles:
            print("No GPU resources to clean up.")
            sys.exit(0)

        # 关闭NVML
        try:
            pynvml.nvmlShutdown()
        except:
            pass

        # 关闭绘图窗口
        try:
            plt.close()
        except:
            pass

        # 检查是否有保存的图片
        if self.all_saved_images:
            print(f"\n{len(self.all_saved_images)} frames saved:")
            for path in self.all_saved_images:
                print(f"  {os.path.basename(path)}")

            # 创建视频
            if self.create_video:
                self.create_video_from_images()

        sys.exit(0)

    def create_video_from_images(self):
        """从图片创建MP4视频"""
        print("\nCreating MP4 video from images...")

        # 确保ffmpeg可用
        if not self.check_ffmpeg():
            print("Error: ffmpeg not found in PATH. Skipping video creation.")
            return

        # 准备输入文件列表
        list_file = os.path.join(self.output_dir, "filelist.txt")
        with open(list_file, 'w') as f:
            for img_path in self.all_saved_images:
                f.write(f"file '{os.path.basename(img_path)}'\n")

        # 创建视频路径
        video_path = os.path.join(self.output_dir, f"{self.video_name}.mp4")

        # 构建ffmpeg命令
        cmd = [
            "ffmpeg",
            "-f", "concat",
            "-safe", "0",
            "-i", list_file,
            "-framerate", str(self.video_fps),
            "-c:v", "libx264",
            "-preset", "medium",
            "-crf", "23",
            "-pix_fmt", "yuv420p",
            "-vf", "scale=1920:-1",  # 缩放为1920宽度
            "-y",  # 覆盖已有文件
            video_path
        ]

        try:
            # 在输出目录中运行ffmpeg
            cwd = os.getcwd()
            os.chdir(self.output_dir)

            print("Running ffmpeg command:")
            print(" ".join(cmd))

            process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)

            # 打印ffmpeg输出
            while True:
                output = process.stdout.readline()
                if output == '' and process.poll() is not None:
                    break
                if output:
                    print(output.strip())

            process.wait()

            if process.returncode == 0:
                print(f"\nVideo successfully created: {video_path}")
                # 清理图片文件（可选）
                # self.cleanup_images()
            else:
                print(f"Video creation failed with exit code {process.returncode}")

            # 删除临时文件列表
            os.remove(list_file)
            os.chdir(cwd)

        except Exception as e:
            print(f"Error creating video: {str(e)}")
            os.chdir(cwd)

    def check_ffmpeg(self):
        """检查ffmpeg是否可用"""
        try:
            subprocess.run(["ffmpeg", "-version"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True
        except (FileNotFoundError, PermissionError):
            print("ffmpeg not found. Please install it with: sudo apt install ffmpeg")
            return False

    def cleanup_images(self):
        """清理保存的图片"""
        print("\nCleaning up image files...")
        for path in self.all_saved_images:
            try:
                os.remove(path)
            except:
                pass

if __name__ == "__main__":
    monitor = GPUMonitor()
    monitor.run()
