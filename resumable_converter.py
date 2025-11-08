#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
VR Video Conversion State Manager
Core component for resumable conversion functionality
"""

import json
import time
from pathlib import Path
from datetime import datetime
from typing import Dict, Optional, Any
import hashlib

class ConversionStateManager:
    """Conversion State Manager - Support for resumable conversion"""
    
    def __init__(self, state_dir="conversion_states"):
        self.state_dir = Path(state_dir)
        self.state_dir.mkdir(exist_ok=True)
        
    def create_task_id(self, input_path: Path, clip_start: float = 0, clip_duration: Optional[float] = None) -> str:
        """Create a unique task ID for the input file and clip settings"""
        # Include file path, mtime, and clip parameters to distinguish different clips from same file
        dur_str = str(clip_duration) if clip_duration is not None else "None"
        file_info = f"{input_path.absolute()}_{input_path.stat().st_mtime}_start={clip_start}_dur={dur_str}"
        return hashlib.md5(file_info.encode()).hexdigest()[:12]
    
    def save_state(self, task_id: str, state_data: Dict[str, Any]):
        """保存转换状态"""
        state_file = self.state_dir / f"{task_id}.json"
        
        # 添加时间戳
        state_data['last_update'] = datetime.now().isoformat()
        
        try:
            with open(state_file, 'w', encoding='utf-8') as f:
                json.dump(state_data, f, indent=2, ensure_ascii=False)
            return True
        except Exception as e:
            print(f"❌ 保存状态失败: {e}")
            return False
    
    def load_state(self, task_id: str) -> Optional[Dict[str, Any]]:
        """加载转换状态"""
        state_file = self.state_dir / f"{task_id}.json"
        
        if not state_file.exists():
            return None
            
        try:
            with open(state_file, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            print(f"❌ 加载状态失败: {e}")
            return None
    
    def find_incomplete_tasks(self) -> Dict[str, Dict[str, Any]]:
        """查找未完成的转换任务"""
        incomplete_tasks = {}
        
        for state_file in self.state_dir.glob("*.json"):
            try:
                with open(state_file, 'r', encoding='utf-8') as f:
                    state = json.load(f)
                
                # 检查是否为未完成任务
                if state.get('status') not in ['completed', 'failed']:
                    task_id = state_file.stem
                    incomplete_tasks[task_id] = state
                    
            except Exception as e:
                print(f"❌ 读取状态文件失败 {state_file}: {e}")
                
        return incomplete_tasks
    
    def delete_state(self, task_id: str):
        """删除状态文件"""
        state_file = self.state_dir / f"{task_id}.json"
        try:
            if state_file.exists():
                state_file.unlink()
        except Exception as e:
            print(f"❌ 删除状态文件失败: {e}")
    
    def verify_stage_integrity(self, stage: str, stage_data: Dict[str, Any]) -> bool:
        """验证阶段完整性"""
        if stage == "frame_extraction":
            # 检查帧提取完整性
            frames_dir = Path(stage_data.get('output_dir', ''))
            if not frames_dir.exists():
                return False
            
            expected_frames = stage_data.get('expected_frames', 0)
            actual_frames = len(list(frames_dir.glob("*.png")))
            
            return actual_frames >= expected_frames * 0.95  # 允许5%误差
            
        elif stage == "rife_interpolation":
            # 检查RIFE插帧完整性
            frames_dir = Path(stage_data.get('output_dir', ''))
            if not frames_dir.exists():
                return False
            
            expected_frames = stage_data.get('expected_frames', 0)
            actual_frames = len(list(frames_dir.glob("*.png")))
            
            return actual_frames >= expected_frames * 0.95
            
        elif stage == "video_encoding":
            # 检查视频编码完整性
            output_file = Path(stage_data.get('output_file', ''))
            if not output_file.exists():
                return False
            
            # 检查文件大小（简单验证）
            return output_file.stat().st_size > 1024  # 至少1KB
            
        return False
    
    def calculate_progress(self, state: Dict[str, Any]) -> float:
        """计算总体进度百分比"""
        stages = ['frame_extraction', 'rife_interpolation', 'video_encoding']
        stage_weights = {'frame_extraction': 30, 'rife_interpolation': 50, 'video_encoding': 20}
        
        total_progress = 0.0
        
        for stage in stages:
            stage_status = state.get('stages', {}).get(stage, {}).get('status', 'pending')
            stage_progress = state.get('stages', {}).get(stage, {}).get('progress', 0)
            
            if stage_status == 'completed':
                stage_contribution = stage_weights[stage]
            elif stage_status == 'running':
                stage_contribution = stage_weights[stage] * (stage_progress / 100)
            else:
                stage_contribution = 0
                
            total_progress += stage_contribution
            
        return min(100.0, total_progress)

class ResumableConverter:
    """支持断点续传的转换器包装类"""
    
    def __init__(self, base_converter, state_manager: ConversionStateManager):
        self.converter = base_converter
        self.state_manager = state_manager
        self.current_task_id = None
        self.current_state = None
        
    def can_resume_task(self, input_path: Path, clip_start: float = 0, clip_duration: Optional[float] = None) -> tuple[bool, Optional[str], Optional[Dict]]:
        """检查是否可以恢复任务"""
        task_id = self.state_manager.create_task_id(input_path, clip_start, clip_duration)
        state = self.state_manager.load_state(task_id)
        
        if not state:
            return False, None, None
            
        # 检查输入文件是否仍然存在且未修改
        if not input_path.exists():
            return False, task_id, state
            
        stored_mtime = state.get('input_file', {}).get('mtime', 0)
        current_mtime = input_path.stat().st_mtime
        
        if abs(current_mtime - stored_mtime) > 1:  # 允许1秒误差
            return False, task_id, state
            
        # 检查是否为未完成任务
        if state.get('status') in ['completed']:
            return False, task_id, state
            
        return True, task_id, state
    
    def resume_conversion(self, input_path: Path, output_dir: Path, target_fps: int = 90, progress_callback=None,
                          clip_start: float = 0, clip_duration: Optional[float] = None) -> bool:
        """恢复中断的转换"""
        can_resume, task_id, state = self.can_resume_task(input_path, clip_start, clip_duration)
        
        if not can_resume:
            print("Cannot resume task, starting fresh")
            return self.start_new_conversion(input_path, output_dir, target_fps, progress_callback)
            
        print(f"Resuming conversion task: {task_id}")
        print(f"Input file: {input_path.name}")
        
        self.current_task_id = task_id
        self.current_state = state
        
        # Calculate current progress
        progress = self.state_manager.calculate_progress(state)
        print(f"Current progress: {progress:.1f}%")
        
        # Determine which stage to resume from
        stages = ['frame_extraction', 'rife_interpolation', 'video_encoding']
        resume_stage = None
        
        for stage in stages:
            stage_data = state.get('stages', {}).get(stage, {})
            stage_status = stage_data.get('status', 'pending')
            
            if stage_status == 'completed':
                # Verify stage integrity
                if not self.state_manager.verify_stage_integrity(stage, stage_data):
                    print(f"Stage {stage} data incomplete, need to re-execute")
                    resume_stage = stage
                    break
                else:
                    print(f"Stage {stage} completed and data intact")
            else:
                # Find first incomplete stage
                resume_stage = stage
                break
        
        if not resume_stage:
            print("All stages completed")
            return True
            
        print(f"Continuing from stage: {resume_stage}")
        
        # Execute remaining stages
        return self._execute_from_stage(resume_stage, input_path, output_dir, target_fps, progress_callback)
    
    def start_new_conversion(self, input_path: Path, output_dir: Path, target_fps: int = 90, progress_callback=None,
                             clip_start: float = 0, clip_duration: Optional[float] = None) -> bool:
        """Start new conversion task"""
        task_id = self.state_manager.create_task_id(input_path, clip_start, clip_duration)
        print(f"Starting new conversion task: {task_id}")
        
        # Get video information
        video_info = self.converter.get_video_info(input_path)
        if not video_info:
            print("Failed to get video information")
            return False
        
        # Initialize state
        initial_state = {
            'task_id': task_id,
            'status': 'running',
            'input_file': {
                'path': str(input_path.absolute()),
                'name': input_path.name,
                'mtime': input_path.stat().st_mtime,
                'size': input_path.stat().st_size
            },
            'output_dir': str(output_dir.absolute()),
            'target_fps': target_fps,
            'clip': {
                'start': clip_start,
                'duration': clip_duration
            },
            'video_info': video_info,
            'stages': {
                'frame_extraction': {'status': 'pending'},
                'rife_interpolation': {'status': 'pending'},
                'video_encoding': {'status': 'pending'}
            },
            'created_at': datetime.now().isoformat()
        }
        
        self.current_task_id = task_id
        self.current_state = initial_state
        self.state_manager.save_state(task_id, initial_state)
        
        # Start execution from first stage
        return self._execute_from_stage('frame_extraction', input_path, output_dir, target_fps, progress_callback,
                                        clip_start, clip_duration)
    
    def _execute_from_stage(self, start_stage: str, input_path: Path, output_dir: Path, target_fps: int, progress_callback=None,
                            clip_start: float = 0, clip_duration: Optional[float] = None) -> bool:
        """Execute conversion from specified stage"""
        stages = ['frame_extraction', 'rife_interpolation', 'video_encoding']
        start_index = stages.index(start_stage)
        
        # Prepare temporary directory
        temp_name = f"{input_path.stem}_temp"
        temp_dir = Path(self.converter.temp_dir) / temp_name
        temp_frames_input = temp_dir / "input_frames"
        temp_frames_output = temp_dir / "output_frames"
        
        try:
            for i, stage in enumerate(stages[start_index:], start_index):
                print(f"\nExecuting stage {i+1}/{len(stages)}: {stage}")
                
                # Update progress callback
                if progress_callback:
                    stage_name = {
                        'frame_extraction': 'extracting',
                        'rife_interpolation': 'interpolating', 
                        'video_encoding': 'encoding'
                    }.get(stage, stage)
                    progress_callback(stage_name, 0, f"Starting {stage_name}")
                
                # Update state
                self.current_state['stages'][stage]['status'] = 'running'
                self.current_state['stages'][stage]['started_at'] = datetime.now().isoformat()
                self.state_manager.save_state(self.current_task_id, self.current_state)
                
                success = False
                
                if stage == 'frame_extraction':
                    if progress_callback:
                        progress_callback(stage_name, 10, "Starting frame extraction...")
                    success = self.converter.extract_frames(input_path, temp_frames_input,
                                                           start_time=clip_start, duration=clip_duration)
                    if progress_callback:
                        progress_callback(stage_name, 50, "Extracting frames...")
                    if success:
                        frame_count = len(list(temp_frames_input.glob("*.png")))
                        self.current_state['stages'][stage].update({
                            'output_dir': str(temp_frames_input),
                            'expected_frames': frame_count,
                            'actual_frames': frame_count
                        })
                        if progress_callback:
                            progress_callback(stage_name, 100, f"Extracted {frame_count} frames")
                        
                elif stage == 'rife_interpolation':
                    if progress_callback:
                        progress_callback(stage_name, 0, "Initializing RIFE...")
                    
                    # 获取输入帧数用于计算预期输出
                    input_frame_count = len(list(temp_frames_input.glob("*.png")))
                    expected_output = input_frame_count * 2  # RIFE默认2倍插帧
                    
                    # 创建RIFE进度回调
                    def rife_progress(current, total, percentage):
                        if progress_callback:
                            details = {
                                'input_frames': input_frame_count,
                                'interpolated_frames': current,
                                'expected_output_frames': total
                            }
                            progress_callback(stage_name, percentage, 
                                            f"Interpolating: {current}/{total} frames",
                                            details=details)
                    
                    success = self.converter.run_rife_interpolation(
                        temp_frames_input, temp_frames_output, 1.5, 
                        progress_callback=rife_progress
                    )
                    
                    if success:
                        frame_count = len(list(temp_frames_output.glob("*.png")))
                        self.current_state['stages'][stage].update({
                            'output_dir': str(temp_frames_output),
                            'expected_frames': frame_count,
                            'actual_frames': frame_count
                        })
                        if progress_callback:
                            progress_callback(stage_name, 100, f"Generated {frame_count} frames")
                        
                elif stage == 'video_encoding':
                    if progress_callback:
                        progress_callback(stage_name, 20, "Preparing video encoding...")
                    output_name = f"{input_path.stem}_90fps.mp4"
                    output_path = output_dir / output_name
                    
                    if progress_callback:
                        progress_callback(stage_name, 60, "Encoding video...")
                    success = self.converter.encode_video(
                        temp_frames_output, output_path, target_fps,
                        self.current_state['video_info']['vr_format'], 
                        self.current_state['video_info']
                    )
                    if success:
                        self.current_state['stages'][stage].update({
                            'output_file': str(output_path),
                            'file_size': output_path.stat().st_size if output_path.exists() else 0
                        })
                        if progress_callback:
                            progress_callback(stage_name, 100, f"Video saved: {output_path.name}")
                
                # Update stage status
                if success:
                    self.current_state['stages'][stage]['status'] = 'completed'
                    self.current_state['stages'][stage]['completed_at'] = datetime.now().isoformat()
                    print(f"✅ 阶段 {stage} 完成")
                else:
                    self.current_state['stages'][stage]['status'] = 'failed'
                    self.current_state['stages'][stage]['failed_at'] = datetime.now().isoformat()
                    self.current_state['status'] = 'failed'
                    self.state_manager.save_state(self.current_task_id, self.current_state)
                    print(f"❌ 阶段 {stage} 失败")
                    return False
                
                self.state_manager.save_state(self.current_task_id, self.current_state)
            
            # 所有阶段完成
            self.current_state['status'] = 'completed'
            self.current_state['completed_at'] = datetime.now().isoformat()
            self.state_manager.save_state(self.current_task_id, self.current_state)
            
            print("🎉 转换完成！")
            return True
            
        except Exception as e:
            print(f"❌ 转换过程中出错: {e}")
            self.current_state['status'] = 'failed'
            self.current_state['error'] = str(e)
            self.state_manager.save_state(self.current_task_id, self.current_state)
            return False
    
    def process_single_video(self, input_path: Path, output_dir: Path, target_fps: int = 90, progress_callback=None,
                             clip_start: float = 0, clip_duration: Optional[float] = None) -> bool:
        """Process single video with resumable support"""
        input_path = Path(input_path)
        output_dir = Path(output_dir)
        
        # Check if task can be resumed
        can_resume, task_id, state = self.can_resume_task(input_path, clip_start, clip_duration)
        
        if can_resume:
            # For GUI, auto-resume without prompt
            if progress_callback:
                return self.resume_conversion(input_path, output_dir, target_fps, progress_callback,
                                              clip_start, clip_duration)
            else:
                choice = input(f"Found incomplete conversion task {task_id}\n"
                              f"File: {input_path.name}\n"
                              f"Progress: {self.state_manager.calculate_progress(state):.1f}%\n"
                              f"Continue conversion? (y/n): ").lower().strip()
                
                if choice == 'y':
                    return self.resume_conversion(input_path, output_dir, target_fps, None,
                                                  clip_start, clip_duration)
                else:
                    print("Cleaning old task, starting fresh...")
                    self.state_manager.delete_state(task_id)
        
        return self.start_new_conversion(input_path, output_dir, target_fps, progress_callback,
                                         clip_start, clip_duration)

if __name__ == "__main__":
    # 演示用法
    from vr_fps_converter import VRFPSConverter
    
    converter = VRFPSConverter()
    state_manager = ConversionStateManager()
    resumable_converter = ResumableConverter(converter, state_manager)
    
    # 查找未完成的任务
    incomplete_tasks = state_manager.find_incomplete_tasks()
    if incomplete_tasks:
        print("📋 发现未完成的转换任务:")
        for task_id, state in incomplete_tasks.items():
            progress = state_manager.calculate_progress(state)
            input_file = state.get('input_file', {}).get('name', 'Unknown')
            print(f"  • {task_id}: {input_file} ({progress:.1f}%)")