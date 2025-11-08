#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
VR视频转换工具 - 支持断点续传版本
在原有功能基础上添加断点续传能力
"""

import sys
import time
from pathlib import Path
from tkinter import Tk, messagebox, filedialog

# 导入原有组件
from vr_fps_converter import VRFPSConverter
from resumable_converter import ConversionStateManager, ResumableConverter

class VRFPSConverterWithResume:
    """集成断点续传功能的VR视频转换器"""
    
    def __init__(self, config_path="config.json"):
        self.base_converter = VRFPSConverter(config_path)
        self.state_manager = ConversionStateManager()
        self.resumable_converter = ResumableConverter(self.base_converter, self.state_manager)
        
    def check_dependencies(self):
        """检查依赖工具"""
        return self.base_converter.check_dependencies()
    
    def show_incomplete_tasks(self):
        """显示未完成的任务"""
        incomplete_tasks = self.state_manager.find_incomplete_tasks()
        
        if not incomplete_tasks:
            print("✅ 没有发现未完成的转换任务")
            return None
            
        print("📋 发现以下未完成的转换任务:")
        print("=" * 60)
        
        for i, (task_id, state) in enumerate(incomplete_tasks.items(), 1):
            progress = self.state_manager.calculate_progress(state)
            input_file = state.get('input_file', {}).get('name', 'Unknown')
            last_update = state.get('last_update', 'Unknown')
            status = state.get('status', 'Unknown')
            
            print(f"{i}. 任务ID: {task_id}")
            print(f"   📂 文件: {input_file}")
            print(f"   📊 进度: {progress:.1f}%")
            print(f"   🔄 状态: {status}")
            print(f"   ⏰ 更新: {last_update}")
            
            # 显示各阶段详情
            stages = state.get('stages', {})
            for stage_name, stage_data in stages.items():
                stage_status = stage_data.get('status', 'pending')
                status_emoji = {'completed': '✅', 'running': '🔄', 'failed': '❌', 'pending': '⏸️'}.get(stage_status, '❓')
                print(f"     {status_emoji} {stage_name}: {stage_status}")
            print()
        
        return incomplete_tasks
    
    def process_incomplete_tasks(self):
        """处理未完成的任务"""
        incomplete_tasks = self.show_incomplete_tasks()
        
        if not incomplete_tasks:
            return False
            
        choice = input("是否要恢复这些未完成的任务？ (y/n): ").lower().strip()
        
        if choice != 'y':
            clean_choice = input("是否清理这些任务状态？ (y/n): ").lower().strip()
            if clean_choice == 'y':
                for task_id in incomplete_tasks.keys():
                    self.state_manager.delete_state(task_id)
                    print(f"🗑️ 已清理任务: {task_id}")
            return False
        
        # 恢复任务
        success_count = 0
        for task_id, state in incomplete_tasks.items():
            input_path = Path(state.get('input_file', {}).get('path', ''))
            output_dir = Path(state.get('output_dir', 'output'))
            target_fps = state.get('target_fps', 90)
            
            if not input_path.exists():
                print(f"❌ 输入文件不存在，跳过任务: {input_path}")
                continue
                
            print(f"\n🔄 恢复任务: {input_path.name}")
            
            try:
                if self.resumable_converter.resume_conversion(input_path, output_dir, target_fps):
                    success_count += 1
                    print(f"✅ 任务恢复成功: {input_path.name}")
                else:
                    print(f"❌ 任务恢复失败: {input_path.name}")
            except Exception as e:
                print(f"❌ 恢复任务时出错 {input_path.name}: {e}")
        
        print(f"\n📊 恢复结果: {success_count}/{len(incomplete_tasks)} 个任务成功")
        return success_count > 0
    
    def process_single_video(self, input_path, output_dir):
        """处理单个视频（支持断点续传）"""
        return self.resumable_converter.process_single_video(
            Path(input_path), Path(output_dir)
        )
    
    def process_directory(self, input_dir, output_dir=None, max_workers=1):
        """批量处理目录（支持断点续传）"""
        input_dir = Path(input_dir)
        if not input_dir.exists():
            print(f"❌ 输入目录不存在: {input_dir}")
            return False
            
        if output_dir is None:
            output_dir = input_dir / "90fps_output"
        else:
            output_dir = Path(output_dir)
            
        output_dir.mkdir(parents=True, exist_ok=True)
        
        # 查找视频文件
        video_files = self.base_converter.find_video_files(input_dir)
        if not video_files:
            print(f"❌ 未找到支持的视频文件: {input_dir}")
            return False
            
        print(f"📁 找到 {len(video_files)} 个视频文件")
        
        # 处理视频（支持断点续传）
        success_count = 0
        for video_file in video_files:
            print(f"\n🎬 处理文件: {video_file.name}")
            
            try:
                if self.process_single_video(video_file, output_dir):
                    success_count += 1
                    print(f"✅ 成功: {video_file.name}")
                else:
                    print(f"❌ 失败: {video_file.name}")
            except Exception as e:
                print(f"❌ 异常 {video_file.name}: {e}")
                
        print(f"\n📊 批量处理完成: {success_count}/{len(video_files)} 成功")
        return success_count > 0

def main():
    """主函数 - 支持断点续传"""
    print("🎬 VR视频FPS转换工具 - 断点续传版")
    print("=" * 50)
    
    converter = VRFPSConverterWithResume()
    
    # 检查依赖
    if not converter.check_dependencies():
        input("按Enter键退出...")
        return

    # 命令行直达模式：如果提供了路径参数，则跳过未完成任务的交互式检查
    skip_resume_check = len(sys.argv) > 1
    if not skip_resume_check:
        # 首先检查是否有未完成的任务
        print("\n🔍 检查未完成的转换任务...")
        if converter.process_incomplete_tasks():
            # 如果有任务被恢复，询问是否继续处理新任务
            continue_choice = input("\n是否继续处理新的转换任务？ (y/n): ").lower().strip()
            if continue_choice != 'y':
                print("👋 程序结束")
                return
    else:
        print("\n🔍 跳过未完成任务检查（命令行直达模式）")
    
    # 处理命令行参数或拖拽
    if len(sys.argv) > 1:
        input_path = sys.argv[1]
    else:
        # GUI选择：文件夹或单个文件
        root = Tk()
        root.withdraw()  # 隐藏主窗口
        
        # 询问处理模式
        choice = messagebox.askyesnocancel(
            "选择处理模式",
            "选择处理模式:\n\n"
            "是(Yes) - 选择单个视频文件\n"
            "否(No) - 选择视频文件夹\n"
            "取消(Cancel) - 退出程序\n\n"
            "💡 支持断点续传功能：\n"
            "• 转换中断后可以继续\n"
            "• 关机重启后可以恢复\n"
            "• 自动检测未完成任务"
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
        print(f"\n🎬 开始处理单个文件: {input_path.name}")
        print("=" * 50)
        print("💡 转换支持断点续传：如果中途中断，下次启动会自动询问是否继续")
        
        # 为单个文件创建输出目录
        output_dir = input_path.parent / "90fps_output"
        
        start_time = time.time()
        success = converter.process_single_video(input_path, output_dir)
        end_time = time.time()
        
        print("=" * 50)
        if success:
            print(f"✅ 处理完成! 耗时: {end_time - start_time:.1f}秒")
            print(f"📁 输出文件: {output_dir / (input_path.stem + '_90fps.mp4')}")
        else:
            print("❌ 处理失败!")
            print("💡 任务状态已保存，下次启动可以选择继续")
            
    elif input_path.is_dir():
        # 处理文件夹
        print(f"\n📁 开始处理文件夹: {input_path}")
        print("=" * 50)
        print("💡 批量转换支持断点续传：每个文件的转换状态独立保存")
        
        start_time = time.time()
        success = converter.process_directory(input_path, max_workers=1)
        end_time = time.time()
        
        print("=" * 50)
        if success:
            print(f"✅ 处理完成! 耗时: {end_time - start_time:.1f}秒")
        else:
            print("❌ 处理失败!")
            print("💡 各文件的转换状态已保存，下次启动可以选择继续")
    else:
        print(f"❌ 错误: 路径不存在或无效: {input_path}")
        
    input("\n按Enter键退出...")

if __name__ == "__main__":
    main()