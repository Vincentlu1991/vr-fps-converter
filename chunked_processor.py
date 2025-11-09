#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
分块处理模块 - 解决大视频占用磁盘空间问题
将大视频分成小块处理，每块处理完立即清理
"""

import os
import subprocess
import json
from pathlib import Path
import logging
import shutil

class ChunkedVideoProcessor:
    """分块视频处理器"""
    
    def __init__(self, chunk_duration=300, temp_dir="temp_processing"):
        """
        初始化分块处理器
        
        Args:
            chunk_duration: 每块的持续时间（秒），默认300秒=5分钟
            temp_dir: 临时目录
        """
        self.chunk_duration = chunk_duration
        self.temp_dir = Path(temp_dir)
        self.logger = logging.getLogger(__name__)
        
    def get_video_duration(self, video_path):
        """获取视频总时长"""
        cmd = [
            'ffprobe', '-v', 'quiet', '-print_format', 'json',
            '-show_format', str(video_path)
        ]
        
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, check=True)
            data = json.loads(result.stdout)
            duration = float(data['format']['duration'])
            return duration
        except Exception as e:
            self.logger.error(f"获取视频时长失败: {e}")
            return None
    
    def calculate_chunks(self, duration):
        """计算需要分成多少块"""
        import math
        num_chunks = math.ceil(duration / self.chunk_duration)
        
        chunks = []
        for i in range(num_chunks):
            start = i * self.chunk_duration
            end = min((i + 1) * self.chunk_duration, duration)
            chunk_duration = end - start
            chunks.append({
                'index': i,
                'start': start,
                'duration': chunk_duration,
                'end': end
            })
        
        return chunks
    
    def process_video_chunked(self, input_path, output_dir, converter, 
                               progress_callback=None):
        """
        分块处理视频
        
        Args:
            input_path: 输入视频路径
            output_dir: 输出目录
            converter: VRFPSConverter 实例
            progress_callback: 进度回调函数
        
        Returns:
            处理后的视频路径
        """
        input_path = Path(input_path)
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        
        # 获取视频时长
        duration = self.get_video_duration(input_path)
        if not duration:
            return None
        
        self.logger.info(f"视频总时长: {duration:.2f}秒")
        
        # 计算分块
        chunks = self.calculate_chunks(duration)
        self.logger.info(f"将视频分成 {len(chunks)} 块处理，每块约 {self.chunk_duration} 秒")
        
        # 存储每块的输出路径
        chunk_outputs = []
        
        try:
            # 处理每一块
            for chunk in chunks:
                chunk_idx = chunk['index']
                self.logger.info(f"\n{'='*60}")
                self.logger.info(f"处理块 {chunk_idx + 1}/{len(chunks)}")
                self.logger.info(f"时间范围: {chunk['start']:.2f}s - {chunk['end']:.2f}s")
                self.logger.info(f"{'='*60}")
                
                # 创建块专用的临时目录
                chunk_temp_dir = self.temp_dir / f"{input_path.stem}_chunk_{chunk_idx}_temp"
                chunk_temp_dir.mkdir(parents=True, exist_ok=True)
                
                # 处理这一块（使用裁剪参数）
                chunk_output = output_dir / f"{input_path.stem}_chunk_{chunk_idx}_90fps.mp4"
                
                # 使用转换器处理（带裁剪参数）
                try:
                    from resumable_converter import ResumableConverter, ConversionStateManager
                    state_manager = ConversionStateManager()
                except (ImportError, ModuleNotFoundError, AttributeError):
                    # 如果导入失败，创建模拟的状态管理器
                    class MockStateManager:
                        def get_state(self, *args): return None
                        def save_state(self, *args): pass
                        def clear_state(self, *args): pass
                        def find_incomplete_tasks(self): return []
                    
                    try:
                        from resumable_converter import ResumableConverter
                        state_manager = MockStateManager()
                    except (ImportError, ModuleNotFoundError):
                        # 如果 resumable_converter 模块也不存在，使用完全模拟的版本
                        class MockResumableConverter:
                            def __init__(self, converter, state_manager):
                                self.converter = converter
                            
                            def process_single_video(self, input_path, output_dir, **kwargs):
                                # 直接使用转换器的方法
                                clip_start = kwargs.get('clip_start', 0)
                                clip_duration = kwargs.get('clip_duration', None)
                                
                                # 简化处理：提取、插帧、编码
                                from pathlib import Path
                                temp_dir = Path("temp_processing") / f"{Path(input_path).stem}_temp"
                                temp_dir.mkdir(parents=True, exist_ok=True)
                                
                                temp_input = temp_dir / "input_frames"
                                temp_output = temp_dir / "output_frames"
                                
                                # 提取帧
                                if not self.converter.extract_frames(input_path, temp_input, clip_start, clip_duration):
                                    return False
                                
                                # RIFE插帧
                                if not self.converter.run_rife_interpolation(temp_input, temp_output):
                                    return False
                                
                                # 编码视频
                                output_file = Path(output_dir) / f"{Path(input_path).stem}_90fps.mp4"
                                video_info = self.converter.get_video_info(input_path)
                                if not self.converter.encode_video(temp_output, output_file, 90, 
                                                                   video_info.get('vr_format', '360'), 
                                                                   video_info):
                                    return False
                                
                                return True
                        
                        ResumableConverter = MockResumableConverter
                        state_manager = MockStateManager()
                
                resumable = ResumableConverter(converter, state_manager)
                
                # 创建分块进度回调
                def chunk_progress(stage, progress, message="", details=None):
                    overall_progress = ((chunk_idx + progress / 100) / len(chunks)) * 100
                    chunk_info = f"块 {chunk_idx + 1}/{len(chunks)}"
                    
                    if progress_callback:
                        progress_callback(
                            stage, 
                            overall_progress, 
                            f"{chunk_info} - {message}",
                            details
                        )
                
                success = resumable.process_single_video(
                    input_path, 
                    output_dir,
                    clip_start=chunk['start'],
                    clip_duration=chunk['duration'],
                    progress_callback=chunk_progress
                )
                
                if not success:
                    self.logger.error(f"块 {chunk_idx} 处理失败")
                    return None
                
                # 检查输出文件
                expected_output = output_dir / f"{input_path.stem}_90fps.mp4"
                if expected_output.exists():
                    # 重命名为带块编号的文件
                    chunk_output = output_dir / f"{input_path.stem}_chunk_{chunk_idx:03d}_90fps.mp4"
                    expected_output.rename(chunk_output)
                    chunk_outputs.append(chunk_output)
                    self.logger.info(f"✓ 块 {chunk_idx} 处理完成: {chunk_output}")
                else:
                    self.logger.error(f"✗ 块 {chunk_idx} 输出文件未找到")
                    return None
                
                # 清理这一块的临时文件
                if chunk_temp_dir.exists():
                    try:
                        shutil.rmtree(chunk_temp_dir)
                        self.logger.info(f"🗑️ 已清理块 {chunk_idx} 的临时文件")
                    except Exception as e:
                        self.logger.warning(f"清理临时文件失败: {e}")
            
            # 所有块处理完成，合并视频
            self.logger.info("\n" + "="*60)
            self.logger.info("开始合并所有块...")
            self.logger.info("="*60)
            
            final_output = self.merge_chunks(chunk_outputs, output_dir, input_path.stem)
            
            # 清理分块文件
            if final_output and final_output.exists():
                for chunk_file in chunk_outputs:
                    try:
                        chunk_file.unlink()
                        self.logger.info(f"🗑️ 已删除分块文件: {chunk_file.name}")
                    except Exception as e:
                        self.logger.warning(f"删除分块文件失败: {e}")
            
            return final_output
            
        except Exception as e:
            self.logger.error(f"分块处理失败: {e}")
            import traceback
            traceback.print_exc()
            return None
    
    def merge_chunks(self, chunk_files, output_dir, base_name):
        """
        合并所有分块视频
        
        Args:
            chunk_files: 分块文件列表
            output_dir: 输出目录
            base_name: 基础文件名
        
        Returns:
            合并后的视频路径
        """
        if not chunk_files:
            return None
        
        # 如果只有一个块，直接重命名
        if len(chunk_files) == 1:
            final_output = output_dir / f"{base_name}_90fps.mp4"
            chunk_files[0].rename(final_output)
            return final_output
        
        # 创建文件列表
        concat_file = output_dir / "concat_list.txt"
        with open(concat_file, 'w', encoding='utf-8') as f:
            for chunk_file in chunk_files:
                # FFmpeg concat 需要相对路径或绝对路径
                f.write(f"file '{chunk_file.absolute()}'\n")
        
        # 合并命令（使用 concat demuxer，速度最快且无损）
        final_output = output_dir / f"{base_name}_90fps.mp4"
        cmd = [
            'ffmpeg', '-y',
            '-f', 'concat',
            '-safe', '0',
            '-i', str(concat_file),
            '-c', 'copy',  # 直接复制，不重新编码
            str(final_output)
        ]
        
        self.logger.info(f"合并命令: {' '.join(cmd)}")
        
        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                check=True
            )
            
            # 清理临时文件列表
            concat_file.unlink()
            
            self.logger.info(f"✅ 视频合并完成: {final_output}")
            return final_output
            
        except subprocess.CalledProcessError as e:
            self.logger.error(f"合并失败: {e}")
            self.logger.error(f"stderr: {e.stderr}")
            return None


def main():
    """测试分块处理"""
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s'
    )
    
    from vr_fps_converter import VRFPSConverter
    
    processor = ChunkedVideoProcessor(chunk_duration=300)  # 5分钟一块
    converter = VRFPSConverter()
    
    # 测试
    input_video = Path("test_video.mp4")
    output_dir = Path("output")
    
    result = processor.process_video_chunked(
        input_video,
        output_dir,
        converter
    )
    
    if result:
        print(f"处理完成: {result}")
    else:
        print("处理失败")


if __name__ == "__main__":
    main()
