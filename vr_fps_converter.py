#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
VR视频批量FPS转换工具 (60fps → 90fps)
支持拖拽文件夹处理，使用FFmpeg + RIFE
保持VR 180°/360°格式，输出H.265/MP4
画质优先设计
"""

import os
import sys
import subprocess
import json
import time
import threading
from pathlib import Path
from tkinter import Tk, messagebox
from concurrent.futures import ThreadPoolExecutor
import logging

class VRFPSConverter:
    def __init__(self, config_path="config.json"):
        self.load_config(config_path)
        self.setup_logging()
        self.temp_dir = Path(self.config['processing']['temp_dir'])
        self.temp_dir.mkdir(exist_ok=True)
        
        # Initialize rife_path to None
        self.rife_path = None
        
        # Automatically check and initialize RIFE path
        self.check_rife()
        
    def load_config(self, config_path):
        """加载配置文件"""
        try:
            with open(config_path, 'r', encoding='utf-8') as f:
                self.config = json.load(f)
        except FileNotFoundError:
            # 使用默认配置
            self.config = {
                "encoding": {"crf": 15, "preset": "slow"},
                "fps_conversion": {"source_fps": 60, "target_fps": 90, "multiplier": 1.5},
                "rife": {"model": "rife-v4.6", "gpu_threads": "1:2:2"},
                "processing": {"max_workers": 1, "temp_dir": "temp_processing", "cleanup_temp": True},
                "supported_formats": [".mp4", ".mov", ".avi", ".mkv", ".m4v", ".webm"],
                "output": {"suffix": "_90fps", "directory": "90fps_output"}
            }
        
        self.supported_formats = set(self.config['supported_formats'])
        self.rife_model = self.config['rife']['model']

    def setup_logging(self):
        """设置日志"""
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(levelname)s - %(message)s',
            handlers=[
                logging.FileHandler('vr_fps_converter.log', encoding='utf-8'),
                logging.StreamHandler(sys.stdout)
            ]
        )
        self.logger = logging.getLogger(__name__)

    def check_dependencies(self):
        """检查依赖工具"""
        dependencies = {
            'ffmpeg': 'ffmpeg -version',
            'ffprobe': 'ffprobe -version'
        }
        
        missing = []
        for tool, cmd in dependencies.items():
            try:
                subprocess.run(cmd.split(), capture_output=True, check=True)
                self.logger.info(f"✓ {tool} 已安装")
            except (subprocess.CalledProcessError, FileNotFoundError):
                missing.append(tool)
                self.logger.error(f"✗ {tool} 未找到")
        
        # 检查RIFE
        if not self.check_rife():
            missing.append('RIFE')
            
        if missing:
            self.logger.error(f"缺少依赖: {', '.join(missing)}")
            return False
        return True

    def check_rife(self):
        """检查RIFE是否可用"""
        # 检查常见RIFE安装路径
        rife_paths = [
            'rife-ncnn-vulkan.exe',
            './rife-ncnn-vulkan.exe',
            'rife/rife-ncnn-vulkan.exe',
            'RIFE/rife-ncnn-vulkan.exe',
            str(Path(__file__).parent / 'rife-ncnn-vulkan.exe')
        ]
        
        for path in rife_paths:
            try:
                result = subprocess.run([path, '--help'], capture_output=True, timeout=5)
                # RIFE的帮助信息输出到stderr
                if 'Usage:' in result.stderr.decode() or 'Usage:' in result.stdout.decode():
                    self.rife_path = path
                    self.logger.info(f"✓ RIFE 找到: {path}")
                    return True
            except:
                continue
                
        self.logger.error("✗ RIFE 未找到，请下载 rife-ncnn-vulkan")
        return False

    def get_video_info(self, video_path):
        """获取视频信息"""
        cmd = [
            'ffprobe', '-v', 'quiet', '-print_format', 'json',
            '-show_format', '-show_streams', str(video_path)
        ]
        
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, check=True)
            data = json.loads(result.stdout)
            
            video_stream = None
            for stream in data['streams']:
                if stream['codec_type'] == 'video':
                    video_stream = stream
                    break
            
            if not video_stream:
                return None
                
            # 解析帧率
            fps_str = video_stream.get('r_frame_rate', '0/1')
            fps_num, fps_den = map(int, fps_str.split('/'))
            fps = fps_num / fps_den if fps_den != 0 else 0
            
            # 检测VR格式
            width = int(video_stream['width'])
            height = int(video_stream['height'])
            vr_format = self.detect_vr_format(width, height)
            
            info = {
                'fps': fps,
                'width': width,
                'height': height,
                'vr_format': vr_format,
                'duration': float(data['format'].get('duration', 0)),
                'codec': video_stream.get('codec_name'),
                'bitrate': int(data['format'].get('bit_rate', 0)),
                'streams': data['streams'],  # 添加原始流信息
                'format': data['format']     # 添加原始格式信息
            }
            
            return info
            
        except Exception as e:
            self.logger.error(f"获取视频信息失败 {video_path}: {e}")
            return None

    def detect_vr_format(self, width, height):
        """检测VR格式"""
        aspect_ratio = width / height
        
        # 常见VR分辨率比例
        if abs(aspect_ratio - 2.0) < 0.1:  # 2:1 -> 360° equirectangular
            return "360"
        elif abs(aspect_ratio - 1.0) < 0.1:  # 1:1 -> 180° side-by-side
            return "180_sbs"
        elif abs(aspect_ratio - 0.5) < 0.1:  # 1:2 -> 180° over-under
            return "180_ou"
        else:
            return "360"  # 默认作为360处理

    def extract_frames(self, input_path, output_dir, start_time=0, duration=None):
        """Extract frames from video with optional start time and duration.
        Order: place -ss/-t after -i for accurate seeking.
        """
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)

        cmd = ['ffmpeg', '-y', '-i', str(input_path)]
        if start_time and float(start_time) > 0:
            cmd.extend(['-ss', str(start_time)])
        if duration and float(duration) > 0:
            cmd.extend(['-t', str(duration)])

        cmd.extend([
            '-vf', 'scale=-1:-1',  # keep original resolution
            '-q:v', '1',            # best quality
            '-start_number', '0',
            str(output_dir / '%08d.png')
        ])

        self.logger.info(f"Extract frames: {input_path} (start={start_time}, duration={duration})")
        return self.run_command(cmd)

    def run_rife_interpolation(self, input_dir, output_dir, fps_multiplier=1.5, progress_callback=None):
        """运行RIFE插帧
        
        Args:
            input_dir: 输入帧目录
            output_dir: 输出帧目录
            fps_multiplier: 帧率倍数（默认1.5）
            progress_callback: 进度回调函数 callback(current, total, percentage)
        """
        self.logger.info(f"🔍 开始RIFE插帧: {input_dir} -> {output_dir}")
        
        input_dir = Path(input_dir)
        output_dir = Path(output_dir)
        
        # Check if RIFE is available
        if not self.rife_path:
            self.logger.error("❌ RIFE path not initialized. Please check RIFE installation.")
            return False
        
        # 详细检查
        self.logger.info(f"输入目录存在: {input_dir.exists()}")
        if input_dir.exists():
            input_frames = list(input_dir.glob("*.png"))
            self.logger.info(f"输入帧数量: {len(input_frames)}")
            if len(input_frames) == 0:
                self.logger.error(f"❌ 输入目录中没有PNG文件: {input_dir}")
                return False
        else:
            self.logger.error(f"❌ 输入目录不存在: {input_dir}")
            return False
        
        self.logger.info(f"RIFE路径: {self.rife_path}")
        self.logger.info(f"RIFE模型: {self.rife_model}")
        
        # 检查RIFE模型目录
        model_path = Path(self.rife_model)
        if not model_path.exists():
            self.logger.error(f"❌ RIFE模型目录不存在: {model_path}")
            return False
        
        try:
            output_dir.mkdir(parents=True, exist_ok=True)
            self.logger.info(f"✓ 输出目录已创建: {output_dir}")
        except Exception as e:
            self.logger.error(f"❌ 创建输出目录失败: {e}")
            return False
        
        # RIFE命令 - 使用默认插帧方式
        cmd = [
            self.rife_path,
            '-i', str(input_dir),
            '-o', str(output_dir),
            '-m', self.rife_model,
            '-v'  # 详细输出
        ]
        
        self.logger.info(f"RIFE插帧处理: {input_dir}")
        self.logger.info(f"RIFE命令: {' '.join(cmd)}")
        
        # 启动RIFE进程
        import subprocess
        import time
        import threading
        
        # 计算预期输出帧数 (RIFE默认是2倍插帧)
        expected_frames = len(input_frames) * 2
        
        # 启动进程
        process = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1
        )
        
        # 进度监控线程
        stop_monitoring = threading.Event()
        
        def monitor_progress():
            """监控输出目录的帧数"""
            while not stop_monitoring.is_set():
                try:
                    current_frames = len(list(output_dir.glob("*.png")))
                    percentage = (current_frames / expected_frames * 100) if expected_frames > 0 else 0
                    
                    if progress_callback:
                        progress_callback(current_frames, expected_frames, min(percentage, 100))
                    
                    if current_frames >= expected_frames:
                        break
                        
                    time.sleep(1)  # 每秒检查一次
                except Exception as e:
                    self.logger.warning(f"进度监控异常: {e}")
                    break
        
        # 启动监控线程
        monitor_thread = threading.Thread(target=monitor_progress, daemon=True)
        monitor_thread.start()
        
        # 等待进程完成
        stdout, stderr = process.communicate()
        stop_monitoring.set()
        monitor_thread.join(timeout=2)
        
        result = process.returncode == 0
        
        if not result:
            self.logger.error(f"RIFE stderr: {stderr}")
        
        if result:
            # 检查输出结果
            output_frames = list(output_dir.glob("*.png"))
            self.logger.info(f"RIFE输出帧数量: {len(output_frames)}")
            if len(output_frames) > len(input_frames):
                self.logger.info("✅ RIFE插帧成功！")
                
                # 立即删除输入帧以节省空间
                try:
                    import shutil
                    shutil.rmtree(input_dir)
                    self.logger.info(f"🗑️ 已删除输入帧目录: {input_dir}")
                except Exception as e:
                    self.logger.warning(f"⚠️ 删除输入帧失败: {e}")
            else:
                self.logger.error("❌ RIFE插帧失败：输出帧数不正确")
                return False
        else:
            self.logger.error("❌ RIFE命令执行失败")
        
        return result

    def encode_video(self, frames_dir, output_path, fps, vr_format, original_info):
        """编码视频为H.265/MP4"""
        frames_pattern = str(Path(frames_dir) / '%08d.png')
        frames_dir = Path(frames_dir)  # 确保是Path对象
        
        # 确保输出目录存在
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        # 简化的H.265编码参数 - 避免过于复杂的参数导致失败
        cmd = [
            'ffmpeg', '-y',
            '-framerate', str(fps),
            '-i', frames_pattern,
            '-c:v', 'libx265',
            '-preset', 'medium',  # 使用medium预设而不是slow
            '-crf', '18',         # 稍微降低质量要求
            '-pix_fmt', 'yuv420p',  # 使用标准像素格式而不是10bit
            '-tag:v', 'hvc1',     # 保持兼容性标签
            '-movflags', '+faststart',  # Web优化
            str(output_path)
        ]
        
        # VR元数据设置 - 仅在必要时添加
        if vr_format == "360":
            cmd.insert(-1, '-metadata:s:v')
            cmd.insert(-1, 'spherical-video=1')
            cmd.insert(-1, '-metadata:s:v')
            cmd.insert(-1, 'projection=equirectangular')
        elif vr_format.startswith("180"):
            cmd.insert(-1, '-metadata:s:v')
            cmd.insert(-1, 'spherical-video=1')
            cmd.insert(-1, '-metadata:s:v')
            cmd.insert(-1, 'projection=half-equirectangular')
        
        # 如果有音频，添加音频处理
        if self.has_audio_stream(original_info):
            cmd.insert(-1, '-c:a')
            cmd.insert(-1, 'aac')
            cmd.insert(-1, '-b:a')
            cmd.insert(-1, '128k')  # 降低音频比特率
        
        self.logger.info(f"编码视频: {output_path}")
        self.logger.info(f"编码命令: {' '.join(cmd)}")
        result = self.run_command(cmd)
        
        # 编码成功后立即删除帧文件以节省空间
        if result:
            try:
                import shutil
                shutil.rmtree(frames_dir)
                self.logger.info(f"🗑️ 已删除输出帧目录: {frames_dir}")
            except Exception as e:
                self.logger.warning(f"⚠️ 删除输出帧失败: {e}")
        
        return result

    def has_audio_stream(self, video_info):
        """检查是否有音频流"""
        if not video_info:
            return False
        
        # 从视频信息中检查是否有音频流
        if 'streams' in video_info:
            for stream in video_info['streams']:
                if stream.get('codec_type') == 'audio':
                    return True
        
        return False

    def run_command(self, cmd, show_progress=True):
        """运行命令，支持实时输出"""
        try:
            self.logger.info(f"运行命令: {' '.join(cmd)}")
            
            if show_progress:
                # 实时显示输出
                process = subprocess.Popen(
                    cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    encoding='utf-8',
                    universal_newlines=True
                )
                
                last_progress_time = 0
                while True:
                    output = process.stdout.readline()
                    if output == '' and process.poll() is not None:
                        break
                    if output:
                        # 显示FFmpeg的进度信息
                        if 'frame=' in output and 'fps=' in output:
                            import time
                            current_time = time.time()
                            if current_time - last_progress_time > 2:  # 每2秒显示一次
                                self.logger.info(f"处理进度: {output.strip()}")
                                last_progress_time = current_time
                        elif 'time=' in output:
                            import time
                            current_time = time.time()
                            if current_time - last_progress_time > 2:
                                self.logger.info(f"进度: {output.strip()}")
                                last_progress_time = current_time
                        # 显示RIFE的进度信息
                        elif '%' in output or 'Processing' in output:
                            self.logger.info(f"RIFE: {output.strip()}")
                
                return_code = process.poll()
                if return_code == 0:
                    return True
                else:
                    self.logger.error(f"命令失败，返回码: {return_code}")
                    return False
            else:
                # 原始方式
                result = subprocess.run(
                    cmd, 
                    capture_output=True, 
                    text=True, 
                    check=True,
                    encoding='utf-8'
                )
                return True
                
        except subprocess.CalledProcessError as e:
            self.logger.error(f"命令失败: {e}")
            self.logger.error(f"错误输出: {e.stderr}")
            return False
        except Exception as e:
            self.logger.error(f"运行命令时出错: {e}")
            return False

    def process_single_video(self, input_path, output_dir):
        """处理单个视频"""
        input_path = Path(input_path)
        output_dir = Path(output_dir)
        
        self.logger.info(f"开始处理: {input_path.name}")
        
        # 获取视频信息
        video_info = self.get_video_info(input_path)
        if not video_info:
            self.logger.error(f"无法获取视频信息: {input_path}")
            return False
            
        # 检查是否为60fps
        if abs(video_info['fps'] - 60) > 1:
            self.logger.warning(f"视频不是60fps ({video_info['fps']}fps): {input_path}")
            # 可以选择跳过或继续处理
            
        # 创建临时目录
        temp_name = input_path.stem + "_temp"
        temp_frames_input = self.temp_dir / temp_name / "input_frames"
        temp_frames_output = self.temp_dir / temp_name / "output_frames"
        
        try:
            # 1. 提取帧
            if not self.extract_frames(input_path, temp_frames_input):
                return False
                
            # 2. RIFE插帧
            if not self.run_rife_interpolation(temp_frames_input, temp_frames_output, 1.5):
                return False
                
            # 3. 编码输出
            output_name = f"{input_path.stem}_90fps.mp4"
            output_path = output_dir / output_name
            
            if not self.encode_video(temp_frames_output, output_path, 90, 
                                   video_info['vr_format'], video_info):
                self.logger.error(f"编码失败，保留临时文件用于调试: {temp_frames_output}")
                return False
                
            self.logger.info(f"完成处理: {output_path}")
            return True
            
        except Exception as e:
            self.logger.error(f"处理失败 {input_path}: {e}")
            return False
        finally:
            # 只在成功时清理临时文件
            if output_path.exists():
                self.cleanup_temp_files(temp_name)
            else:
                self.logger.info(f"保留临时文件用于调试: {self.temp_dir / temp_name}")

    def cleanup_temp_files(self, temp_name):
        """清理临时文件"""
        temp_path = self.temp_dir / temp_name
        if temp_path.exists():
            try:
                import shutil
                shutil.rmtree(temp_path)
                self.logger.info(f"清理临时文件: {temp_path}")
            except Exception as e:
                self.logger.warning(f"清理临时文件失败: {e}")

    def find_video_files(self, directory):
        """查找目录中的视频文件"""
        directory = Path(directory)
        video_files = []
        
        for file_path in directory.rglob('*'):
            if file_path.is_file() and file_path.suffix.lower() in self.supported_formats:
                video_files.append(file_path)
                
        return video_files

    def process_directory(self, input_dir, output_dir=None, max_workers=1):
        """批量处理目录"""
        input_dir = Path(input_dir)
        if not input_dir.exists():
            self.logger.error(f"输入目录不存在: {input_dir}")
            return False
            
        if output_dir is None:
            output_dir = input_dir / "90fps_output"
        else:
            output_dir = Path(output_dir)
            
        output_dir.mkdir(parents=True, exist_ok=True)
        
        # 查找视频文件
        video_files = self.find_video_files(input_dir)
        if not video_files:
            self.logger.warning(f"未找到支持的视频文件: {input_dir}")
            return False
            
        self.logger.info(f"找到 {len(video_files)} 个视频文件")
        
        # 处理视频
        success_count = 0
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = []
            for video_file in video_files:
                future = executor.submit(self.process_single_video, video_file, output_dir)
                futures.append((video_file, future))
                
            for video_file, future in futures:
                try:
                    if future.result():
                        success_count += 1
                        self.logger.info(f"✓ 成功: {video_file.name}")
                    else:
                        self.logger.error(f"✗ 失败: {video_file.name}")
                except Exception as e:
                    self.logger.error(f"✗ 异常 {video_file.name}: {e}")
                    
        self.logger.info(f"批量处理完成: {success_count}/{len(video_files)} 成功")
        return success_count > 0

def main():
    """主函数"""
    converter = VRFPSConverter()
    
    # 检查依赖
    if not converter.check_dependencies():
        input("按Enter键退出...")
        return
    
    # 处理命令行参数或拖拽
    if len(sys.argv) > 1:
        input_path = sys.argv[1]
    else:
        # GUI选择：文件夹或单个文件
        root = Tk()
        root.withdraw()  # 隐藏主窗口
        
        from tkinter import filedialog, messagebox
        
        # 询问处理模式
        choice = messagebox.askyesnocancel(
            "选择处理模式",
            "选择处理模式:\n\n"
            "是(Yes) - 选择单个视频文件\n"
            "否(No) - 选择视频文件夹\n"
            "取消(Cancel) - 退出程序"
        )
        
        if choice is None:  # 用户点击取消
            root.destroy()
            print("用户取消操作")
            return
        elif choice:  # 用户选择单个文件
            input_path = filedialog.askopenfilename(
                title="选择要处理的VR视频文件",
                filetypes=[
                    ("视频文件", "*.mp4 *.mov *.avi *.mkv *.m4v *.webm"),
                    ("MP4文件", "*.mp4"),
                    ("MOV文件", "*.mov"),
                    ("所有文件", "*.*")
                ]
            )
        else:  # 用户选择文件夹
            input_path = filedialog.askdirectory(title="选择要处理的视频文件夹")
        
        root.destroy()
        
        if not input_path:
            print("未选择文件或文件夹")
            return
    
    # 判断输入路径类型并处理
    input_path = Path(input_path)
    
    if input_path.is_file():
        # 处理单个文件
        print(f"\n开始处理单个文件: {input_path.name}")
        print("=" * 50)
        
        # 为单个文件创建输出目录
        output_dir = input_path.parent / "90fps_output"
        
        start_time = time.time()
        success = converter.process_single_video(input_path, output_dir)
        end_time = time.time()
        
        print("=" * 50)
        if success:
            print(f"✓ 处理完成! 耗时: {end_time - start_time:.1f}秒")
            print(f"输出文件: {output_dir / (input_path.stem + '_90fps.mp4')}")
        else:
            print("✗ 处理失败!")
            
    elif input_path.is_dir():
        # 处理文件夹
        print(f"\n开始处理文件夹: {input_path}")
        print("=" * 50)
        
        start_time = time.time()
        success = converter.process_directory(input_path, max_workers=1)  # VR视频处理建议单线程
        end_time = time.time()
        
        print("=" * 50)
        if success:
            print(f"✓ 处理完成! 耗时: {end_time - start_time:.1f}秒")
        else:
            print("✗ 处理失败!")
    else:
        print(f"错误: 路径不存在或无效: {input_path}")
        
    input("\n按Enter键退出...")

if __name__ == "__main__":
    main()