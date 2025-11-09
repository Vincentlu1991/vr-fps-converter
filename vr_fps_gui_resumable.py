#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
VR Video Converter GUI - Resumable Version
GUI interface with resumable conversion support
"""

import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import json
import threading
import queue
from pathlib import Path
import time

from vr_fps_converter import VRFPSConverter
from resumable_converter import ConversionStateManager, ResumableConverter

class VRFPSConverterGUIResumable:
    """VR Video Converter GUI with resumable conversion support"""
    
    def __init__(self, root):
        self.root = root
        self.root.title("VR Video Converter - Resumable Edition")
        self.root.geometry("700x600")
        
        # Initialize components
        self.base_converter = VRFPSConverter()
        self.state_manager = ConversionStateManager()
        self.resumable_converter = ResumableConverter(self.base_converter, self.state_manager)
        
        # GUI state
        self.processing = False
        self.current_task_id = None
        self.log_queue = queue.Queue()
        
        # Progress tracking
        self.start_time = None
        self.last_progress = 0
        self.progress_history = []
        
        # Detailed progress info
        self.total_frames = 0
        self.extracted_frames = 0
        self.interpolated_frames = 0
        self.current_stage = ""
        self.current_file = ""
        
        self.setup_gui()
        self.check_incomplete_tasks_on_startup()
        
        # Start log processing thread
        self.root.after(100, self.process_log_queue)
    
    def setup_gui(self):
        """Setup GUI interface"""
        # Main frame
        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        
        # Title
        title_label = ttk.Label(main_frame, text="VR Video 60fps → 90fps Converter", 
                               font=("Arial", 16, "bold"))
        title_label.grid(row=0, column=0, columnspan=3, pady=(0, 10))
        
        # Resumable feature notice
        resume_label = ttk.Label(main_frame, text="Resumable Support: Auto-resume after interruption", 
                                font=("Arial", 9), foreground="blue")
        resume_label.grid(row=1, column=0, columnspan=3, pady=(0, 10))
        
        # Input selection
        input_frame = ttk.LabelFrame(main_frame, text="Input Selection", padding="5")
        input_frame.grid(row=2, column=0, columnspan=3, sticky=(tk.W, tk.E), pady=(0, 10))
        
        self.input_type = tk.StringVar(value="file")
        ttk.Radiobutton(input_frame, text="Single File", variable=self.input_type, 
                       value="file").grid(row=0, column=0, sticky=tk.W)
        ttk.Radiobutton(input_frame, text="Folder", variable=self.input_type, 
                       value="folder").grid(row=0, column=1, sticky=tk.W)
        # React to mode change to enable/disable estimate button
        self.input_type.trace_add("write", lambda *args: self.update_estimate_button_state())
        
        # File/Folder selection
        ttk.Label(input_frame, text="Select File/Folder:").grid(row=1, column=0, sticky=tk.W, pady=(5, 0))
        
        self.input_path = tk.StringVar()
        self.input_entry = ttk.Entry(input_frame, textvariable=self.input_path, width=50)
        self.input_entry.grid(row=1, column=1, sticky=(tk.W, tk.E), padx=(5, 0), pady=(5, 0))
        
        ttk.Button(input_frame, text="Browse...", 
                  command=self.browse_input).grid(row=1, column=2, padx=(5, 0), pady=(5, 0))
        
        # Output directory
        ttk.Label(input_frame, text="Output Directory:").grid(row=2, column=0, sticky=tk.W, pady=(5, 0))
        
        self.output_path = tk.StringVar()
        self.output_entry = ttk.Entry(input_frame, textvariable=self.output_path, width=50)
        self.output_entry.grid(row=2, column=1, sticky=(tk.W, tk.E), padx=(5, 0), pady=(5, 0))
        
        ttk.Button(input_frame, text="Browse...", 
                  command=self.browse_output).grid(row=2, column=2, padx=(5, 0), pady=(5, 0))
        
        # Clip settings (start seconds and customizable duration)
        clip_frame = ttk.LabelFrame(main_frame, text="Clip Settings (optional)", padding="5")
        clip_frame.grid(row=3, column=0, columnspan=3, sticky=(tk.W, tk.E), pady=(0, 10))

        ttk.Label(clip_frame, text="Start Seconds:").grid(row=0, column=0, sticky=tk.W)
        self.clip_start_var = tk.StringVar(value="0")
        self.clip_start_entry = ttk.Entry(clip_frame, textvariable=self.clip_start_var, width=10)
        self.clip_start_entry.grid(row=0, column=1, sticky=tk.W, padx=(5, 15))

        ttk.Label(clip_frame, text="Duration (s):").grid(row=0, column=2, sticky=tk.W)
        self.clip_duration_var = tk.StringVar(value="60")
        self.clip_duration_entry = ttk.Entry(clip_frame, textvariable=self.clip_duration_var, width=10)
        self.clip_duration_entry.grid(row=0, column=3, sticky=tk.W, padx=(5, 0))
        
        # Chunked processing option (NEW)
        ttk.Label(clip_frame, text="Chunked Mode:").grid(row=0, column=4, sticky=tk.W, padx=(15, 5))
        self.chunked_mode_var = tk.BooleanVar(value=False)
        self.chunked_checkbox = ttk.Checkbutton(
            clip_frame, 
            text="Enable (saves disk space)", 
            variable=self.chunked_mode_var,
            command=self.on_chunked_mode_change
        )
        self.chunked_checkbox.grid(row=0, column=5, sticky=tk.W)
        
        ttk.Label(clip_frame, text="Chunk Size (s):").grid(row=0, column=6, sticky=tk.W, padx=(10, 5))
        self.chunk_size_var = tk.StringVar(value="300")
        self.chunk_size_entry = ttk.Entry(clip_frame, textvariable=self.chunk_size_var, width=8, state=tk.DISABLED)
        self.chunk_size_entry.grid(row=0, column=7, sticky=tk.W)

        # Info labels: video duration and clip preview
        self.video_duration_label = ttk.Label(clip_frame, text="Video length: unknown")
        self.video_duration_label.grid(row=1, column=0, columnspan=4, sticky=tk.W, pady=(5, 0))
        self.clip_preview_label = ttk.Label(clip_frame, text="Will export: [start, start+60] s", foreground="gray")
        self.clip_preview_label.grid(row=2, column=0, columnspan=4, sticky=tk.W)
        self.current_input_duration_s = None

        # Clip status (shows clamp info when applied)
        self.clip_status_label = ttk.Label(clip_frame, text="", foreground="#666666")
        self.clip_status_label.grid(row=3, column=0, columnspan=4, sticky=tk.W)

        # Estimate frames: multi-line colored result
        estimate_frame = ttk.Frame(clip_frame)
        estimate_frame.grid(row=4, column=0, columnspan=4, sticky=(tk.W, tk.E), pady=(5, 0))
        self.estimate_button = ttk.Button(estimate_frame, text="Estimate Frames", command=self.estimate_frames)
        self.estimate_button.grid(row=0, column=0, sticky=tk.W)
        self.estimate_input_label = ttk.Label(estimate_frame, text="", foreground="#555555")
        self.estimate_input_label.grid(row=0, column=1, padx=(10,0), sticky=tk.W)
        self.estimate_output_label = ttk.Label(estimate_frame, text="", foreground="#0a6e2a")
        self.estimate_output_label.grid(row=1, column=0, columnspan=3, sticky=tk.W, pady=(2,0))
        # Hint when estimate is disabled
        self.estimate_hint_label = ttk.Label(estimate_frame, text="", foreground="#888888")
        self.estimate_hint_label.grid(row=0, column=2, padx=(10,0), sticky=tk.W)

        # Update preview when start seconds/duration changes
        def on_clip_change(*_):
            self.update_clip_preview()
        self.clip_start_var.trace_add("write", lambda *args: on_clip_change())
        self.clip_duration_var.trace_add("write", lambda *args: on_clip_change())

        # Task management
        task_frame = ttk.LabelFrame(main_frame, text="Task Management", padding="5")
        task_frame.grid(row=4, column=0, columnspan=3, sticky=(tk.W, tk.E), pady=(0, 10))
        
        ttk.Button(task_frame, text="Check Incomplete Tasks", 
                  command=self.check_incomplete_tasks).grid(row=0, column=0, padx=(0, 5))
        ttk.Button(task_frame, text="Clear Task States", 
                  command=self.cleanup_task_states).grid(row=0, column=1, padx=5)
        
        self.task_count_label = ttk.Label(task_frame, text="No incomplete tasks")
        self.task_count_label.grid(row=0, column=2, padx=(10, 0))
        
        # Control buttons
        control_frame = ttk.Frame(main_frame)
        control_frame.grid(row=5, column=0, columnspan=3, pady=(0, 10))
        
        self.start_button = ttk.Button(control_frame, text="Start Conversion", 
                                      command=self.start_conversion)
        self.start_button.grid(row=0, column=0, padx=(0, 5))
        
        self.stop_button = ttk.Button(control_frame, text="Stop Conversion", 
                                     command=self.stop_conversion, state=tk.DISABLED)
        self.stop_button.grid(row=0, column=1, padx=5)
        
        # Progress display
        progress_frame = ttk.LabelFrame(main_frame, text="Conversion Progress", padding="5")
        progress_frame.grid(row=6, column=0, columnspan=3, sticky=(tk.W, tk.E), pady=(0, 10))
        
        self.progress_var = tk.DoubleVar()
        self.progress_bar = ttk.Progressbar(progress_frame, variable=self.progress_var, 
                                           maximum=100, mode='determinate')
        self.progress_bar.grid(row=0, column=0, columnspan=3, sticky=(tk.W, tk.E), pady=(0, 5))
        
        # Progress info row
        progress_info_frame = ttk.Frame(progress_frame)
        progress_info_frame.grid(row=1, column=0, columnspan=3, sticky=(tk.W, tk.E), pady=(5, 0))
        
        self.progress_label = ttk.Label(progress_info_frame, text="Ready")
        self.progress_label.grid(row=0, column=0, sticky=tk.W)
        
        self.progress_percent = ttk.Label(progress_info_frame, text="0%", font=("Arial", 10, "bold"))
        self.progress_percent.grid(row=0, column=1, padx=(10, 0))
        
        self.time_label = ttk.Label(progress_info_frame, text="")
        self.time_label.grid(row=0, column=2, sticky=tk.E)
        
        # Detailed progress info
        detail_frame = ttk.Frame(progress_frame)
        detail_frame.grid(row=2, column=0, columnspan=3, sticky=(tk.W, tk.E), pady=(5, 0))
        
        self.frame_info_label = ttk.Label(detail_frame, text="", font=("Arial", 9))
        self.frame_info_label.grid(row=0, column=0, sticky=tk.W)
        
        self.stage_detail_label = ttk.Label(detail_frame, text="", font=("Arial", 9), foreground="green")
        self.stage_detail_label.grid(row=1, column=0, sticky=tk.W, pady=(2, 0))
        
        # ETA label
        self.eta_label = ttk.Label(progress_frame, text="", font=("Arial", 9), foreground="blue")
        self.eta_label.grid(row=3, column=0, columnspan=3, sticky=tk.W, pady=(2, 0))
        
        # Log display
        log_frame = ttk.LabelFrame(main_frame, text="Conversion Log", padding="5")
        log_frame.grid(row=7, column=0, columnspan=3, sticky=(tk.W, tk.E, tk.N, tk.S), pady=(0, 10))
        
    # Create text box and scrollbar
        self.log_text = tk.Text(log_frame, height=15, wrap=tk.WORD)
        scrollbar = ttk.Scrollbar(log_frame, orient=tk.VERTICAL, command=self.log_text.yview)
        self.log_text.configure(yscrollcommand=scrollbar.set)
        
        self.log_text.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        scrollbar.grid(row=0, column=1, sticky=(tk.N, tk.S))
        
        # Configure weights
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)
        main_frame.columnconfigure(1, weight=1)
        main_frame.rowconfigure(7, weight=1)
        input_frame.columnconfigure(1, weight=1)
        progress_frame.columnconfigure(1, weight=1)
        progress_info_frame.columnconfigure(1, weight=1)
        log_frame.columnconfigure(0, weight=1)
        log_frame.rowconfigure(0, weight=1)
        # Initialize estimate button state
        self.update_estimate_button_state()

    def update_video_info(self, path: Path):
        """Load video info (duration) for a single file and update labels."""
        try:
            self.current_input_duration_s = None
            if path and path.exists() and path.is_file():
                info = self.base_converter.get_video_info(path)
                if info and 'duration' in info and info['duration']:
                    self.current_input_duration_s = float(info['duration'])
                    self.video_duration_label.config(text=f"Video length: {int(self.current_input_duration_s)}s")
                else:
                    self.video_duration_label.config(text="Video length: unknown")
            else:
                self.video_duration_label.config(text="Video length: unknown")
        except Exception:
            self.video_duration_label.config(text="Video length: unknown")
        finally:
            self.update_clip_preview()
    
    def on_chunked_mode_change(self):
        """处理分块模式切换"""
        if self.chunked_mode_var.get():
            self.chunk_size_entry.config(state=tk.NORMAL)
            # 禁用裁剪设置（分块模式会处理整个视频）
            self.clip_start_entry.config(state=tk.DISABLED)
            self.clip_duration_entry.config(state=tk.DISABLED)
            self.log_message("ℹ️ 分块模式已启用 - 将自动分段处理以节省磁盘空间")
        else:
            self.chunk_size_entry.config(state=tk.DISABLED)
            self.clip_start_entry.config(state=tk.NORMAL)
            self.clip_duration_entry.config(state=tk.NORMAL)
            self.log_message("ℹ️ 分块模式已禁用")

    def update_clip_preview(self):
        """Update clip range preview label based on start seconds and known duration."""
        try:
            start_str = self.clip_start_var.get().strip()
            start_val = int(start_str) if start_str.isdigit() else 0
        except Exception:
            start_val = 0
        try:
            dur_str = self.clip_duration_var.get().strip()
            dur_val = int(dur_str) if dur_str.isdigit() else 60
            if dur_val <= 0:
                dur_val = 60
        except Exception:
            dur_val = 60

        end_val = start_val + dur_val

        if self.current_input_duration_s is not None:
            total = int(self.current_input_duration_s)
            shown_end = min(end_val, total)
            self.clip_preview_label.config(text=f"Will export: [{start_val}, {shown_end}] s (total {total}s)")
        else:
            self.clip_preview_label.config(text=f"Will export: [{start_val}, {end_val}] s")

    def clamp_clip_values(self, path: Path, start_val: int, dur_val: int):
        """Clamp start/duration using actual video length. Returns (start, duration, total_length or None)."""
        total = None
        try:
            if path and path.exists() and path.is_file():
                info = self.base_converter.get_video_info(path)
                if info and info.get('duration'):
                    total = float(info['duration'])
                    original_start, original_dur = start_val, dur_val
                    if start_val >= total:
                        start_val = max(0, int(total) - 1)
                    max_dur = max(1, int(total) - start_val)
                    if dur_val > max_dur:
                        dur_val = max_dur
                    # If changed, update status label (no log here; caller may log)
                    if (start_val != original_start) or (dur_val != original_dur):
                        self.clip_status_label.config(text=f"Clamped clip to start {start_val}s, duration {dur_val}s (total {int(total)}s)", foreground="#aa5500")
                    else:
                        self.clip_status_label.config(text="")
        except Exception:
            pass
        return start_val, dur_val, total

    def estimate_frames(self):
        """Estimate input and output frame counts (reuses clamp logic)."""
        try:
            self.estimate_input_label.config(text="")
            self.estimate_output_label.config(text="")
            start_val = int(self.clip_start_var.get().strip()) if self.clip_start_var.get().strip().isdigit() else 0
            dur_val = int(self.clip_duration_var.get().strip()) if self.clip_duration_var.get().strip().isdigit() else 60
            if dur_val <= 0:
                dur_val = 60

            path_str = self.input_path.get().strip()
            p = Path(path_str) if path_str else None
            if not p or not p.exists() or not p.is_file():
                self.estimate_input_label.config(text="Select a single file to estimate", foreground="#aa0000")
                return

            info = self.base_converter.get_video_info(p)
            if not info or not info.get('fps'):
                self.estimate_input_label.config(text="Unable to read video FPS", foreground="#aa0000")
                return

            start_val, dur_val, total = self.clamp_clip_values(p, start_val, dur_val)
            self.clip_start_var.set(str(start_val))
            self.clip_duration_var.set(str(dur_val))
            self.update_clip_preview()

            src_fps = float(info['fps'])
            in_frames = int(round(src_fps * dur_val))
            out_frames = int(round(90 * dur_val))
            total_txt = f"total {int(total)}s" if total else "length unknown"
            effective_txt = f"effective {dur_val}s from start {start_val}s"
            self.estimate_input_label.config(text=f"Input ≈ {in_frames} frames @ {src_fps:.2f}fps ({total_txt}, {effective_txt})", foreground="#555555")
            self.estimate_output_label.config(text=f"Output ≈ {out_frames} frames @ 90fps", foreground="#0a6e2a")
        except Exception as e:
            self.estimate_input_label.config(text=f"Estimate error: {e}", foreground="#aa0000")
    
    def browse_input(self):
        """Browse input file/folder"""
        if self.input_type.get() == "file":
            filename = filedialog.askopenfilename(
                title="Select VR Video File",
                filetypes=[
                    ("Video Files", "*.mp4 *.mov *.avi *.mkv *.m4v *.webm"),
                    ("All Files", "*.*")
                ]
            )
            if filename:
                self.input_path.set(filename)
                # Auto-set output directory
                input_dir = Path(filename).parent
                self.output_path.set(str(input_dir / "90fps_output"))
                # Update video info for preview
                self.update_video_info(Path(filename))
        else:
            dirname = filedialog.askdirectory(title="Select Video Folder")
            if dirname:
                self.input_path.set(dirname)
                # Auto-set output directory
                self.output_path.set(str(Path(dirname) / "90fps_output"))
                # Unknown duration for folder
                self.current_input_duration_s = None
                self.video_duration_label.config(text="Video length: unknown")
                self.update_clip_preview()
        # After selecting, update estimate button state
        self.update_estimate_button_state()

    def update_estimate_button_state(self):
        """Enable button only when in single file mode with a valid file selected; show hint when disabled."""
        try:
            if getattr(self, 'estimate_button', None) is None:
                return
            if self.input_type.get() != "file":
                self.estimate_button.config(state=tk.DISABLED)
                self.estimate_hint_label.config(text="(Disabled in folder mode)")
                return
            path_str = self.input_path.get().strip()
            p = Path(path_str) if path_str else None
            if p and p.exists() and p.is_file():
                self.estimate_button.config(state=tk.NORMAL)
                self.estimate_hint_label.config(text="")
            else:
                self.estimate_button.config(state=tk.DISABLED)
                self.estimate_hint_label.config(text="(Select a file to enable)")
        except Exception:
            try:
                self.estimate_button.config(state=tk.DISABLED)
                self.estimate_hint_label.config(text="(Unavailable)")
            except Exception:
                pass
    
    def calculate_eta(self, current_progress):
        """Calculate estimated time to completion"""
        if not self.start_time or current_progress <= 0:
            return "Calculating..."
        
        elapsed_time = time.time() - self.start_time
        
        # Add to progress history for smoothing
        self.progress_history.append((time.time(), current_progress))
        
        # Keep only recent history (last 10 data points)
        if len(self.progress_history) > 10:
            self.progress_history = self.progress_history[-10:]
        
        # Simple linear estimation (more reliable)
        if current_progress > 0.5:  # Only calculate ETA after some meaningful progress
            total_estimated_time = elapsed_time * (100 / current_progress)
            remaining_time = total_estimated_time - elapsed_time
            
            # Add some buffer for safety
            remaining_time = remaining_time * 1.1
            
            return self.format_time(max(0, remaining_time))
        
        return "Calculating..."
    
    def format_time(self, seconds):
        """Format seconds into human readable time"""
        if seconds < 0:
            return "Almost done"
        
        if seconds < 60:
            return f"{int(seconds)}s"
        elif seconds < 3600:
            minutes = int(seconds // 60)
            secs = int(seconds % 60)
            return f"{minutes}m {secs}s"
        else:
            hours = int(seconds // 3600)
            minutes = int((seconds % 3600) // 60)
            return f"{hours}h {minutes}m"
    
    def update_detailed_progress(self, stage, progress, details, filename):
        """Update detailed progress information"""
        # Update current file info
        if filename:
            self.current_file = filename
        
        # Update frame information based on stage
        if stage == 'extracting':
            if details and 'total_frames' in details:
                total = details.get('total_frames', 'Unknown')
                extracted = details.get('extracted_frames', 0)
                self.frame_info_label.config(
                    text=f"File: {filename} | Total frames: {total} | Extracted: {extracted}"
                )
                self.stage_detail_label.config(text="Extracting video frames for processing")
            else:
                self.frame_info_label.config(text=f"File: {filename} | Extracting frames...")
                self.stage_detail_label.config(text="Reading video file and extracting individual frames")
                
        elif stage == 'interpolating':
            if details:
                input_frames = details.get('input_frames', 0)
                interpolated = details.get('interpolated_frames', 0)
                expected = details.get('expected_output_frames', 0)
                self.frame_info_label.config(
                    text=f"Input: {input_frames} frames | Output: {interpolated}/{expected} frames"
                )
                self.stage_detail_label.config(text="AI interpolation: Creating intermediate frames for 90fps")
            else:
                self.frame_info_label.config(text="Running RIFE AI interpolation...")
                self.stage_detail_label.config(text="AI is generating new frames between existing ones")
                
        elif stage == 'encoding':
            if details and 'output_file' in details:
                output_file = details['output_file']
                self.frame_info_label.config(text=f"Encoding to: {output_file}")
                self.stage_detail_label.config(text="Combining frames into final 90fps video")
            else:
                self.frame_info_label.config(text="Encoding final video...")
                self.stage_detail_label.config(text="Compressing frames into H.265 video file")
        else:
            self.frame_info_label.config(text=f"Processing: {filename}")
            self.stage_detail_label.config(text=f"Current stage: {stage}")
    
    def browse_output(self):
        """Browse output directory"""
        dirname = filedialog.askdirectory(title="Select Output Directory")
        if dirname:
            self.output_path.set(dirname)
    
    def check_incomplete_tasks_on_startup(self):
        """Check incomplete tasks on startup"""
        incomplete_tasks = self.state_manager.find_incomplete_tasks()
        
        if incomplete_tasks:
            count = len(incomplete_tasks)
            self.task_count_label.config(text=f"Found {count} incomplete tasks", foreground="orange")
            
            # Auto-show incomplete tasks dialog
            self.root.after(1000, lambda: self.show_incomplete_tasks_dialog(incomplete_tasks))
        else:
            self.task_count_label.config(text="No incomplete tasks", foreground="green")
    
    def show_incomplete_tasks_dialog(self, incomplete_tasks):
        """Show incomplete tasks dialog"""
        result = messagebox.askyesno(
            "Incomplete Tasks Found", 
            f"Found {len(incomplete_tasks)} incomplete conversion tasks.\n\nDo you want to resume these tasks?"
        )
        
        if result:
            self.resume_incomplete_tasks(incomplete_tasks)
    
    def resume_incomplete_tasks(self, incomplete_tasks):
        """Resume incomplete tasks"""
        self.log_message(f"Starting to resume {len(incomplete_tasks)} incomplete tasks")
        
        def resume_thread():
            success_count = 0
            
            for task_id, state in incomplete_tasks.items():
                if not self.processing:
                    break
                    
                input_path = Path(state.get('input_file', {}).get('path', ''))
                output_dir = Path(state.get('output_dir', 'output'))
                target_fps = state.get('target_fps', 90)
                
                if not input_path.exists():
                    self.log_message(f"Input file not found, skipping: {input_path.name}")
                    continue
                
                self.log_message(f"Resuming task: {input_path.name}")
                
                try:
                    if self.resumable_converter.resume_conversion(input_path, output_dir, target_fps):
                        success_count += 1
                        self.log_message(f"Task resumed successfully: {input_path.name}")
                    else:
                        self.log_message(f"Task resume failed: {input_path.name}")
                        
                except Exception as e:
                    self.log_message(f"Error resuming task {input_path.name}: {e}")
            
            self.log_message(f"Resume result: {success_count}/{len(incomplete_tasks)} tasks successful")
            self.processing = False
            self.reset_ui()
            self.update_task_count()
        
        # Start resume thread
        self.processing = True
        self.start_button.config(state=tk.DISABLED)
        self.stop_button.config(state=tk.NORMAL)
        
        thread = threading.Thread(target=resume_thread, daemon=True)
        thread.start()
    
    def check_incomplete_tasks(self):
        """Manually check incomplete tasks"""
        incomplete_tasks = self.state_manager.find_incomplete_tasks()
        
        if incomplete_tasks:
            self.show_incomplete_tasks_dialog(incomplete_tasks)
        else:
            messagebox.showinfo("Task Status", "No incomplete conversion tasks found")
        
        self.update_task_count()
    
    def cleanup_task_states(self):
        """Clean up task states"""
        incomplete_tasks = self.state_manager.find_incomplete_tasks()
        
        if not incomplete_tasks:
            messagebox.showinfo("Task Status", "No incomplete task states to clean up")
            return
        
        result = messagebox.askyesno(
            "Confirm Cleanup", 
            f"Found {len(incomplete_tasks)} incomplete task states\n\n"
            "Are you sure you want to clean them up? This operation cannot be undone."
        )
        
        if result:
            for task_id in incomplete_tasks.keys():
                self.state_manager.delete_state(task_id)
            
            self.log_message(f"Cleaned up {len(incomplete_tasks)} task states")
            self.update_task_count()
    
    def update_task_count(self):
        """Update task count display"""
        incomplete_tasks = self.state_manager.find_incomplete_tasks()
        count = len(incomplete_tasks)
        
        if count > 0:
            self.task_count_label.config(text=f"Found {count} incomplete tasks", foreground="orange")
        else:
            self.task_count_label.config(text="No incomplete tasks", foreground="green")
    
    def start_conversion(self):
        """Start conversion"""
        input_path = self.input_path.get().strip()
        output_path = self.output_path.get().strip()
        clip_start = self.clip_start_var.get().strip()
        clip_duration = self.clip_duration_var.get().strip()
        # Validate clip_start numeric
        if clip_start == "":
            clip_start = "0"
        import re
        if not re.match(r"^[0-9]+$", clip_start):
            messagebox.showerror("Error", "Start Seconds must be a non-negative integer")
            return
        clip_start_val = int(clip_start)
        # Validate clip_duration numeric and >=1
        if clip_duration == "":
            clip_duration = "60"
        if not re.match(r"^[0-9]+$", clip_duration):
            messagebox.showerror("Error", "Duration must be a positive integer (seconds)")
            return
        clip_duration_val = int(clip_duration)
        if clip_duration_val <= 0:
            messagebox.showerror("Error", "Duration must be at least 1 second")
            return
        
        if not input_path:
            messagebox.showerror("Error", "Please select input file or folder")
            return
        
        if not Path(input_path).exists():
            messagebox.showerror("Error", "Input path does not exist")
            return
        
        if not output_path:
            messagebox.showerror("Error", "Please select output directory")
            return
        
        # Unified clamp using shared function
        try:
            p = Path(input_path)
            if p.exists() and p.is_file():
                clip_start_val, clip_duration_val, _ = self.clamp_clip_values(p, clip_start_val, clip_duration_val)
                self.clip_start_var.set(str(clip_start_val))
                self.clip_duration_var.set(str(clip_duration_val))
                self.update_video_info(p)
        except Exception:
            pass

        # Start conversion thread
        self.processing = True
        self.start_button.config(state=tk.DISABLED)
        self.stop_button.config(state=tk.NORMAL)

        thread = threading.Thread(
            target=self.conversion_thread,
            args=(input_path, output_path, clip_start_val, clip_duration_val),
            daemon=True
        )
        thread.start()
    
    def conversion_thread(self, input_path, output_path, clip_start, clip_duration):
        """Conversion thread with progress updates"""
        try:
            self.log_message("Starting conversion task")
            self.log_message(f"Input: {input_path}")
            self.log_message(f"Output: {output_path}")
            
            input_path = Path(input_path)
            output_path = Path(output_path)
            
            # Initialize timing
            self.start_time = time.time()
            self.progress_history = []
            
            # Reset progress
            self.progress_var.set(0)
            self.progress_percent.config(text="0%")
            self.progress_label.config(text="Initializing...")
            self.time_label.config(text="Elapsed: 0s")
            self.eta_label.config(text="")
            
            # Check if chunked mode is enabled
            use_chunked = self.chunked_mode_var.get()
            
            if use_chunked and input_path.is_file():
                # Use chunked processing
                self.log_message("🔄 Using chunked processing mode")
                chunk_size = int(self.chunk_size_var.get()) if self.chunk_size_var.get().isdigit() else 300
                
                from chunked_processor import ChunkedVideoProcessor
                processor = ChunkedVideoProcessor(chunk_duration=chunk_size)
                
                result = processor.process_video_chunked(
                    input_path,
                    output_path,
                    self.base_converter,
                    progress_callback=lambda stage, progress, message, details=None: 
                        self.root.after(0, lambda: self.update_progress_ui(stage, progress, message, details))
                )
                
                if result:
                    self.log_message(f"✅ Conversion completed: {result}")
                else:
                    self.log_message("❌ Conversion failed")
                    
                return
            
            if input_path.is_file():
                # Single file with clip; adjust start if exceeds duration
                adj_start = clip_start
                try:
                    info = self.base_converter.get_video_info(input_path)
                    if info and info.get('duration'):
                        total = float(info['duration'])
                        if total > 0 and adj_start >= total:
                            adj_start = max(0, int(total) - clip_duration)
                            self.log_message(f"Start seconds exceeds video length; adjusted to {adj_start}s")
                            # Reflect into UI
                            self.clip_start_var.set(str(adj_start))
                            self.update_video_info(input_path)
                except Exception:
                    pass
                success = self.process_single_video_with_progress(input_path, output_path, adj_start, clip_duration)
            else:
                # Folder
                success = self.process_directory_with_progress(input_path, output_path, clip_start, clip_duration)
            
            end_time = time.time()
            duration = end_time - self.start_time
            
            if success:
                self.log_message(f"Conversion completed! Duration: {duration:.1f}s")
                self.progress_var.set(100)
                self.progress_label.config(text="Conversion completed")
            else:
                self.log_message("Conversion failed!")
                self.log_message("Task state saved, can resume later")
            
        except Exception as e:
            self.log_message(f"Error during conversion: {e}")
        finally:
            self.processing = False
            self.reset_ui()
            self.update_task_count()
    
    def process_single_video_with_progress(self, input_path, output_dir, clip_start, clip_duration):
        """Process single video with progress updates"""
        self.progress_label.config(text=f"Processing: {input_path.name}")
        
        # Create progress callback
        def progress_callback(stage, progress, message="", details=None):
            # Update progress bar
            stage_weights = {
                'extracting': 20,
                'interpolating': 65,
                'encoding': 15
            }
            
            # Calculate base progress from completed stages
            stage_order = ['extracting', 'interpolating', 'encoding']
            try:
                current_stage_index = stage_order.index(stage)
                base_progress = sum(stage_weights[stage_order[i]] for i in range(current_stage_index))
                stage_progress = (progress / 100) * stage_weights.get(stage, 0)
                total_progress = base_progress + stage_progress
                
                # Ensure progress doesn't exceed 100%
                total_progress = min(total_progress, 100)
                
                self.progress_var.set(total_progress)
                
                # Update percentage display
                self.progress_percent.config(text=f"{total_progress:.1f}%")
                
                # Update elapsed time
                if self.start_time:
                    elapsed = time.time() - self.start_time
                    self.time_label.config(text=f"Elapsed: {self.format_time(elapsed)}")
                    
                    # Update ETA - fix the calculation
                    if total_progress > 1:  # Avoid division by zero
                        eta = self.calculate_eta(total_progress)
                        self.eta_label.config(text=f"ETA: {eta}")
                
                # Update main progress label
                if message:
                    self.progress_label.config(text=f"{stage.title()}: {message}")
                else:
                    self.progress_label.config(text=f"{stage.title()}: {progress:.1f}%")
                
                # Update detailed frame information
                self.update_detailed_progress(stage, progress, details, input_path.name)
                    
                # Update in next GUI cycle
                self.root.update_idletasks()
            except (ValueError, KeyError):
                # Fallback for unknown stages
                self.progress_label.config(text=f"{stage.title()}: {message or f'{progress:.1f}%'}")
        
        # Use resumable converter with progress callback
        return self.resumable_converter.process_single_video(
            input_path, output_dir, progress_callback=progress_callback,
            clip_start=clip_start, clip_duration=clip_duration
        )
    
    def process_directory_with_progress(self, input_dir, output_dir, clip_start, clip_duration):
        """Process directory with progress updates"""
        video_files = self.base_converter.find_video_files(input_dir)
        if not video_files:
            self.log_message("No supported video files found")
            return False
        
        self.log_message(f"Found {len(video_files)} video files")
        
        success_count = 0
        for i, video_file in enumerate(video_files, 1):
            if not self.processing:
                break
            
            self.log_message(f"Processing file {i}/{len(video_files)}: {video_file.name}")
            
            # Create progress callback for batch processing
            def batch_progress_callback(stage, progress, message="", details=None):
                # Calculate overall progress for batch
                file_progress = ((i - 1) / len(video_files)) * 100
                current_file_progress = (progress / len(video_files))
                total_progress = file_progress + current_file_progress
                
                # Ensure progress doesn't exceed 100%
                total_progress = min(total_progress, 100)
                
                self.progress_var.set(total_progress)
                
                # Update percentage display
                self.progress_percent.config(text=f"{total_progress:.1f}%")
                
                # Update elapsed time and ETA
                if self.start_time:
                    elapsed = time.time() - self.start_time
                    self.time_label.config(text=f"Elapsed: {self.format_time(elapsed)}")
                    
                    if total_progress > 1:
                        eta = self.calculate_eta(total_progress)
                        self.eta_label.config(text=f"ETA: {eta}")
                
                if message:
                    self.progress_label.config(text=f"File {i}/{len(video_files)} - {stage.title()}: {message}")
                else:
                    self.progress_label.config(text=f"File {i}/{len(video_files)} - {stage.title()}: {progress:.1f}%")
                
                # Update detailed progress for batch
                self.update_detailed_progress(stage, progress, details, f"{video_file.name} ({i}/{len(video_files)})")
                
                # Update GUI
                self.root.update_idletasks()
            
            try:
                if self.resumable_converter.process_single_video(
                    video_file, output_dir, progress_callback=batch_progress_callback,
                    clip_start=clip_start, clip_duration=clip_duration
                ):
                    success_count += 1
                    self.log_message(f"Success: {video_file.name}")
                else:
                    self.log_message(f"Failed: {video_file.name}")
            except Exception as e:
                self.log_message(f"Exception {video_file.name}: {e}")
        
        self.log_message(f"Batch processing completed: {success_count}/{len(video_files)} successful")
        return success_count > 0
    
    def stop_conversion(self):
        """Stop conversion"""
        self.processing = False
        self.log_message("User stopped conversion")
        self.log_message("Task state saved, can resume later")
        self.reset_ui()
    
    def reset_ui(self):
        """Reset UI state"""
        self.start_button.config(state=tk.NORMAL)
        self.stop_button.config(state=tk.DISABLED)
        if self.progress_var.get() < 100:
            self.progress_label.config(text="Ready")
            self.progress_percent.config(text="0%")
            self.time_label.config(text="")
            self.eta_label.config(text="")
            self.frame_info_label.config(text="")
            self.stage_detail_label.config(text="")
    
    def log_message(self, message):
        """Add log message to queue"""
        self.log_queue.put(message)
    
    def process_log_queue(self):
        """Process log queue"""
        try:
            while True:
                message = self.log_queue.get_nowait()
                
                # Add timestamp
                timestamp = time.strftime("%H:%M:%S")
                formatted_message = f"[{timestamp}] {message}\n"
                
                # Insert to text box
                self.log_text.insert(tk.END, formatted_message)
                self.log_text.see(tk.END)
                
        except queue.Empty:
            pass
        finally:
            # Continue processing queue
            self.root.after(100, self.process_log_queue)

def main():
    """Main function"""
    root = tk.Tk()
    app = VRFPSConverterGUIResumable(root)
    # Pre-fill input path if provided via command line (drag & drop to BAT)
    try:
        import sys
        if len(sys.argv) > 1:
            arg_path = sys.argv[1]
            if arg_path:
                app.input_path.set(arg_path)
                # Auto-set output directory if file
                p = Path(arg_path)
                if p.exists():
                    if p.is_file():
                        app.output_path.set(str(p.parent / "90fps_output"))
                        app.update_video_info(p)
                    else:
                        app.output_path.set(str(p / "90fps_output"))
                        app.current_input_duration_s = None
                        app.video_duration_label.config(text="Video length: unknown")
                        app.update_clip_preview()
    except Exception:
        pass
    root.mainloop()

if __name__ == "__main__":
    main()