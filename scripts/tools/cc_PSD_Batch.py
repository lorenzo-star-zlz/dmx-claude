#!/usr/bin/python3

import numpy as np
import matplotlib.pyplot as plt
from scipy import signal
import os
import glob
import argparse

# 设置matplotlib在非交互环境下工作
plt.switch_backend('Agg')

def get_signal_data(file):
    """从CSV文件读取信号数据（第2列作为信号，第1列作为时间）"""
    data = np.loadtxt(file,delimiter=',',skiprows=1,usecols=(21, 12))
    signal_data = data[:,1]  # 信号数据
    t = data[:, 0]            # 时间向量
    if len(t) < 2:
        raise ValueError(f"文件 {file} 时间数据不足，无法计算采样频率")
    fs = 1 / (t[1] - t[0]) + 1
    return signal_data, t, fs

def process_csv_file(csv_file, psd_output_dir, fft_output_dir):
    """处理单个CSV文件，计算PSD和快速FFT并保存结果"""
    try:
        # 读取信号数据
        signal_data, t, fs = get_signal_data(csv_file)
        base_name = os.path.splitext(os.path.basename(csv_file))[0]

        # ----------------------
        # 处理PSD
        # ----------------------
        # 计算PSD参数
        nperseg = int(t.size / 4)
        noverlap = int(nperseg / 2)

        # 计算功率谱密度
        frequencies, psd = signal.welch(
            signal_data,
            fs=fs,
            window='hann',
            nperseg=nperseg,
            noverlap=noverlap,
            nfft=2 * nperseg
        )
        # 转换为dB/Hz单位
        psd_db = 10 * np.log10(psd / (2e-5 **2))

        # 过滤掉20Hz以下的频率数据
        mask = frequencies >= 20
        filtered_freq = frequencies[mask]
        filtered_psd = psd_db[mask]

        # 如果过滤后没有数据，抛出异常
        if len(filtered_freq) == 0:
            raise ValueError("过滤20Hz以下数据后无有效频率点")

        # 绘制幅频图（使用过滤后的数据）
        plt.figure(figsize=(10, 6))
        plt.plot(filtered_freq, filtered_psd, label='PSD', color='#f759ab', linestyle='-')

        # 图表设置
        plt.legend(loc='lower left', fontsize='large', frameon=True)
        plt.title(f'PSD - {base_name}', fontsize=16)
        plt.xlabel('Frequency [Hz]', fontsize=16)
        plt.ylabel('Power/Frequency [dB/Hz]', fontsize=16)
        plt.xlim(filtered_freq.min(), filtered_freq.max())

        # 动态设置Y轴范围
        y_min, y_max = filtered_psd.min(), filtered_psd.max()
        y_pad = (y_max - y_min) * 0.1
        plt.ylim(y_min - y_pad, y_max + y_pad)

        plt.xscale('log')
        plt.xticks(fontsize=16)
        plt.yticks(fontsize=16)
        plt.tight_layout()

        # 保存PSD图像
        psd_img_file = os.path.join(psd_output_dir, f"{base_name}.png")
        plt.savefig(psd_img_file, dpi=300, bbox_inches='tight')
        plt.close()

        # 保存PSD数据到CSV
        psd_data = np.column_stack((frequencies, psd_db))
        psd_csv_file = os.path.join(psd_output_dir, f"{base_name}_psd.csv")
        np.savetxt(psd_csv_file, psd_data, delimiter=',',
                  header='Frequency [Hz],Power/Frequency [dB/Hz]', comments='')

        # ----------------------
        # 处理快速FFT
        # ----------------------
        n = len(signal_data)
        # 计算FFT
        yf = np.fft.fft(signal_data)
        xf = np.fft.fftfreq(n, 1/fs)[:n//2]
        # 计算幅度谱
        yf_abs = 2.0/n * np.abs(yf[:n//2])

        # 过滤掉20Hz以下的FFT频率数据
        fft_mask = xf >= 20
        filtered_xf = xf[fft_mask]
        filtered_yf_abs = yf_abs[fft_mask]

        # 如果过滤后没有数据，抛出异常
        if len(filtered_xf) == 0:
            raise ValueError("过滤20Hz以下数据后无有效FFT频率点")

        # 绘制FFT图像（使用过滤后的数据）
        plt.figure(figsize=(10, 6))
        plt.plot(filtered_xf, filtered_yf_abs, label='FFT', color='#4facfe', linestyle='-')
        plt.legend(loc='lower left', fontsize='large', frameon=True)
        plt.title(f'FFT - {base_name}', fontsize=16)
        plt.xlabel('Frequency [Hz]', fontsize=16)
        plt.ylabel('Amplitude', fontsize=16)
        # 设置X轴范围为过滤后的频率范围
        plt.xlim(filtered_xf.min(), filtered_xf.max())
        # 动态设置Y轴范围
        y_min_fft, y_max_fft = filtered_yf_abs.min(), filtered_yf_abs.max()
        y_pad_fft = (y_max_fft - y_min_fft) * 0.1 if (y_max_fft - y_min_fft) != 0 else 0.1
        plt.ylim(y_min_fft - y_pad_fft, y_max_fft + y_pad_fft)

        plt.xscale('log')
        plt.xticks(fontsize=16)
        plt.yticks(fontsize=16)
        plt.tight_layout()

        # 保存FFT图像
        fft_img_file = os.path.join(fft_output_dir, f"{base_name}_fft.png")
        plt.savefig(fft_img_file, dpi=300, bbox_inches='tight')
        plt.close()

        # 保存FFT数据到CSV（保存过滤后的数据）
        fft_data = np.column_stack((filtered_xf, filtered_yf_abs))
        fft_csv_file = os.path.join(fft_output_dir, f"{base_name}_fft.csv")
        np.savetxt(fft_csv_file, fft_data, delimiter=',',
                  header='Frequency [Hz],Amplitude', comments='')

        print(f"已处理: {csv_file} -> PSD: {psd_img_file}, FFT: {fft_img_file}")

    except Exception as e:
        print(f"处理文件 {csv_file} 时出错: {str(e)}")

def main():
    # 解析命令行参数
    parser = argparse.ArgumentParser(description='批量处理CSV文件生成PSD和FFT结果')
    parser.add_argument('-s', '--source', required=True, help='CSV文件所在的目标目录')
    args = parser.parse_args()

    # 验证源目录是否存在
    if not os.path.isdir(args.source):
        print(f"错误：目录 {args.source} 不存在")
        return

    # 创建结果目录
    psd_output_dir = os.path.join(args.source, 'PSD')
    fft_output_dir = os.path.join(args.source, 'FFT')
    os.makedirs(psd_output_dir, exist_ok=True)
    os.makedirs(fft_output_dir, exist_ok=True)

    print(f"PSD结果将保存到: {psd_output_dir}")
    print(f"FFT结果将保存到: {fft_output_dir}")

    # 获取目标目录中所有CSV文件
    csv_files = glob.glob(os.path.join(args.source, "*.csv"))

    if not csv_files:
        print(f"在目录 {args.source} 中未找到CSV文件")
        return

    # 批量处理所有CSV文件
    for csv_file in csv_files:
        process_csv_file(csv_file, psd_output_dir, fft_output_dir)

    print("所有文件处理完成")

if __name__ == "__main__":
    main()
