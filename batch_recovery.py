#!/usr/bin/env python3
"""
批量恢复剩余临时文件夹的脚本
处理除了已完成的 10451123 之外的其他文件夹
"""

import os
import subprocess
import json
from pathlib import Path

def get_temp_folders():
    """获取所有临时文件夹"""
    temp_processing = Path("temp_processing")
    if not temp_processing.exists():
        print("❌ temp_processing 文件夹不存在")
        return []
    
    folders = []
    for item in temp_processing.iterdir():
        if item.is_dir() and item.name.endswith("-2160p_temp"):
            folders.append(item)
    
    return sorted(folders)

def create_video_from_frames(frames_dir, output_path, fps=60):
    """从帧序列创建视频"""
    print(f"🎬 开始处理: {frames_dir}")
    print(f"📁 输出到: {output_path}")
    
    # 检查帧文件命名格式
    first_frame = sorted(frames_dir.glob("*.png"))[0]
    frame_pattern = first_frame.name
    
    if frame_pattern.startswith("frame_"):
        input_pattern = f"{frames_dir}/frame_%08d.png"
    else:
        # 检测数字格式 (如 00056114.png)
        input_pattern = f"{frames_dir}/%08d.png"
    
    # FFmpeg 命令 - 使用更高效的设置
    cmd = [
        "ffmpeg", "-y",
        "-framerate", str(fps),
        "-i", input_pattern,
        "-c:v", "libx265",
        "-preset", "medium",  # 平衡质量和速度
        "-crf", "23",         # 较好的质量
        "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        str(output_path)
    ]
    
    print("🚀 FFmpeg 命令:")
    print(" ".join(cmd))
    
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=7200)  # 2小时超时
        
        if result.returncode == 0:
            print(f"✅ 成功创建视频: {output_path}")
            return True
        else:
            print(f"❌ FFmpeg 错误: {result.stderr}")
            return False
            
    except subprocess.TimeoutExpired:
        print("⏰ FFmpeg 处理超时")
        return False
    except Exception as e:
        print(f"❌ 处理异常: {e}")
        return False

def get_folder_size_gb(folder_path):
    """快速估算文件夹大小（GB）"""
    try:
        # 使用 PowerShell 快速计算
        cmd = f'powershell -Command "(Get-ChildItem -Path \'{folder_path}\' -Recurse | Measure-Object -Property Length -Sum).Sum / 1GB"'
        result = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=30)
        if result.returncode == 0:
            return float(result.stdout.strip())
    except:
        pass
    return 0

def main():
    print("批量恢复临时文件夹")
    print("=" * 50)
    
    # 检查输出目录
    output_dir = Path("recovered_videos")
    output_dir.mkdir(exist_ok=True)
    
    # 获取临时文件夹
    temp_folders = get_temp_folders()
    if not temp_folders:
        print("❌ 没有找到临时文件夹")
        return
    
    print(f"📂 找到 {len(temp_folders)} 个临时文件夹")
    
    # 检查已处理的文件
    completed = []
    if (output_dir / "10451123_recovered.mp4").exists():
        completed.append("10451123")
        print("✅ 10451123 已完成恢复")
    
    # 处理剩余文件夹
    for folder in temp_folders:
        folder_id = folder.name.split("-")[0]
        
        if folder_id in completed:
            print(f"⏭️ 跳过已完成: {folder_id}")
            continue
        
        print(f"\n🔄 处理文件夹: {folder.name}")
        
        # 检查大小
        size_gb = get_folder_size_gb(folder)
        print(f"📊 文件夹大小: {size_gb:.1f} GB")
        
        # 检查帧文件 - 尝试两种可能的目录名
        frames_dir = folder / "frames"
        if not frames_dir.exists():
            frames_dir = folder / "input_frames"
            if not frames_dir.exists():
                print(f"❌ 帧文件夹不存在: {frames_dir}")
                continue
        
        # 检查帧文件 - 尝试不同的命名模式
        frame_files = list(frames_dir.glob("frame_*.png"))
        if not frame_files:
            frame_files = list(frames_dir.glob("*.png"))  # 尝试所有 PNG 文件
        
        if not frame_files:
            print(f"❌ 没有找到帧文件")
            continue
        
        print(f"🎞️ 找到 {len(frame_files)} 个帧文件")
        
        # 创建输出视频
        output_path = output_dir / f"{folder_id}_recovered.mp4"
        
        print(f"⚡ 开始恢复视频...")
        success = create_video_from_frames(frames_dir, output_path)
        
        if success:
            print(f"✅ 成功恢复: {folder_id}")
            
            # 询问是否删除临时文件
            print(f"\n🗑️ 恢复成功！是否删除临时文件夹以释放 {size_gb:.1f} GB 空间？")
            response = input("输入 'yes' 确认删除，其他键跳过: ").strip().lower()
            
            if response == 'yes':
                try:
                    import shutil
                    shutil.rmtree(folder)
                    print(f"🆓 已删除临时文件夹，释放 {size_gb:.1f} GB")
                except Exception as e:
                    print(f"❌ 删除失败: {e}")
            else:
                print("⏭️ 保留临时文件夹")
        else:
            print(f"❌ 恢复失败: {folder_id}")
    
    print("\n🏁 批量恢复完成！")
    
    # 显示恢复的视频
    recovered_videos = list(output_dir.glob("*_recovered.mp4"))
    if recovered_videos:
        print(f"\n📹 已恢复的视频文件:")
        for video in recovered_videos:
            file_size = video.stat().st_size / (1024**3)  # GB
            print(f"  - {video.name}: {file_size:.2f} GB")

if __name__ == "__main__":
    main()