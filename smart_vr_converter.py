#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Enhanced VR Video Converter with Smart Segment Processing
Implements space-efficient processing by limiting temp usage to 100GB
"""

import os
import json
import subprocess
import time
import logging
from pathlib import Path
from typing import Optional, Dict, List, Tuple, Callable
import hashlib
from datetime import datetime
import shutil
import psutil

class SmartVRConverter:
    def __init__(self, config_path="config.json", max_temp_gb=100):
        self.max_temp_gb = max_temp_gb
        self.load_config(config_path)
        self.setup_logging()
        self.temp_dir = Path(self.config['processing']['temp_dir'])
        self.temp_dir.mkdir(exist_ok=True)
        self.rife_path = None
        self.conversion_states_dir = Path("conversion_states")
        self.conversion_states_dir.mkdir(exist_ok=True)
        
        # Progress callback
        self.progress_callback = None
        
    def set_progress_callback(self, callback: Callable):
        """Set progress callback for GUI updates"""
        self.progress_callback = callback
        
    def report_progress(self, stage: str, progress: float, details: str = ""):
        """Report progress to callback if available"""
        if self.progress_callback:
            self.progress_callback(stage, progress, details)
            
    def load_config(self, config_path):
        """Load configuration from file"""
        try:
            with open(config_path, 'r', encoding='utf-8') as f:
                self.config = json.load(f)
        except FileNotFoundError:
            # Default configuration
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
        """Setup logging system"""
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(levelname)s - %(message)s',
            handlers=[
                logging.FileHandler('smart_converter.log'),
                logging.StreamHandler()
            ]
        )
        self.logger = logging.getLogger(__name__)
        
    def check_dependencies(self):
        """Check for required dependencies"""
        dependencies = ['ffmpeg', 'ffprobe']
        missing = []
        
        for dep in dependencies:
            try:
                subprocess.run([dep, '-version'], capture_output=True, timeout=5)
            except (subprocess.TimeoutExpired, FileNotFoundError):
                missing.append(dep)
        
        if missing:
            self.logger.error(f"Missing dependencies: {', '.join(missing)}")
            return False
        return True
        
    def check_rife(self):
        """Check if RIFE is available"""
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
                if 'Usage:' in result.stderr.decode() or 'Usage:' in result.stdout.decode():
                    self.rife_path = path
                    self.logger.info(f"✓ RIFE found: {path}")
                    return True
            except:
                continue
                
        self.logger.error("✗ RIFE not found, please download rife-ncnn-vulkan")
        return False
        
    def get_disk_usage_gb(self, path: Path) -> float:
        """Get directory size in GB"""
        if not path.exists():
            return 0.0
        
        try:
            # Use PowerShell for accurate Windows disk usage
            cmd = f'powershell "Get-ChildItem -Path \'{path}\' -Recurse | Measure-Object -Property Length -Sum | Select-Object Sum"'
            result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
            
            if result.returncode == 0:
                lines = result.stdout.strip().split('\n')
                for line in lines:
                    if line.strip().isdigit():
                        return int(line) / (1024**3)  # Convert to GB
        except Exception as e:
            self.logger.warning(f"Failed to get size for {path}: {e}")
        
        return 0.0
        
    def get_video_info(self, video_path):
        """Get video information using ffprobe"""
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
                
            # Parse frame rate
            fps_str = video_stream.get('r_frame_rate', '0/1')
            if '/' in fps_str:
                num, den = map(int, fps_str.split('/'))
                fps = num / den if den != 0 else 0
            else:
                fps = float(fps_str)
            
            # Parse duration
            duration = float(data['format'].get('duration', 0))
            
            return {
                'fps': fps,
                'width': int(video_stream.get('width', 0)),
                'height': int(video_stream.get('height', 0)),
                'duration': duration,
                'codec': video_stream.get('codec_name', ''),
                'bitrate': int(data['format'].get('bit_rate', 0)),
                'streams': data['streams'],
                'format': data['format'],
                'vr_format': self.detect_vr_format(video_stream)
            }
            
        except Exception as e:
            self.logger.error(f"Failed to get video info: {e}")
            return None
            
    def detect_vr_format(self, video_stream):
        """Detect VR format based on resolution"""
        width = int(video_stream.get('width', 0))
        height = int(video_stream.get('height', 0))
        
        if width == 0 or height == 0:
            return "unknown"
        
        aspect_ratio = width / height
        
        if abs(aspect_ratio - 2.0) < 0.1:  # 2:1 ratio
            return "360"
        elif abs(aspect_ratio - 1.0) < 0.1:  # 1:1 ratio  
            return "180"
        else:
            return "flat"
            
    def estimate_segment_size_gb(self, duration_seconds: float, video_info: Dict) -> float:
        """Estimate temp storage size for a segment"""
        # Base estimation: resolution * fps * duration * bytes_per_pixel * compression_factor
        width = video_info.get('width', 1920)
        height = video_info.get('height', 1080) 
        fps = video_info.get('fps', 60)
        
        # PNG storage estimation (conservative)
        bytes_per_pixel = 4  # RGBA
        compression_factor = 0.7  # PNG compression
        
        # Input frames size
        input_frames_gb = (width * height * bytes_per_pixel * fps * duration_seconds * compression_factor) / (1024**3)
        
        # Output frames (interpolated) - roughly 1.5x more frames
        output_frames_gb = input_frames_gb * 1.5
        
        # Total temp storage (input + output + safety margin)
        total_gb = (input_frames_gb + output_frames_gb) * 1.2  # 20% safety margin
        
        return total_gb
        
    def calculate_smart_segments(self, video_info: Dict) -> List[Tuple[float, float]]:
        """Calculate smart segments based on available space"""
        duration = video_info['duration']
        
        # Estimate size for the full video
        full_size_gb = self.estimate_segment_size_gb(duration, video_info)
        
        if full_size_gb <= self.max_temp_gb:
            # Process entire video at once
            return [(0, duration)]
        
        # Calculate segment duration that fits in our limit
        max_segment_duration = duration * (self.max_temp_gb / full_size_gb) * 0.9  # 10% safety margin
        
        # Ensure minimum segment duration (e.g., 30 seconds)
        min_segment_duration = 30
        if max_segment_duration < min_segment_duration:
            self.logger.warning(f"Segment duration {max_segment_duration:.1f}s is very small")
            max_segment_duration = min_segment_duration
        
        # Create segments
        segments = []
        current_time = 0
        
        while current_time < duration:
            segment_end = min(current_time + max_segment_duration, duration)
            segment_duration = segment_end - current_time
            segments.append((current_time, segment_duration))
            current_time = segment_end
            
        self.logger.info(f"Splitting video into {len(segments)} segments, "
                        f"max {max_segment_duration:.1f}s each")
        
        return segments
        
    def extract_frames_segment(self, video_path: Path, output_dir: Path, 
                              start_time: float, duration: float, fps: float) -> bool:
        """Extract frames for a specific time segment"""
        try:
            output_dir.mkdir(parents=True, exist_ok=True)
            
            # Calculate frame numbers for consistent naming
            start_frame = int(start_time * fps)
            
            cmd = [
                'ffmpeg', '-y',
                '-ss', str(start_time),  # Start time
                '-t', str(duration),     # Duration
                '-i', str(video_path),
                '-vf', f'fps={fps}',     # Extract at specific FPS
                '-start_number', str(start_frame),  # Start frame numbering
                str(output_dir / '%08d.png')
            ]
            
            self.logger.info(f"Extracting frames: {start_time:.1f}s + {duration:.1f}s")
            
            result = subprocess.run(cmd, capture_output=True, text=True)
            
            if result.returncode == 0:
                frame_count = len(list(output_dir.glob("*.png")))
                self.logger.info(f"✓ Extracted {frame_count} frames")
                return True
            else:
                self.logger.error(f"Frame extraction failed: {result.stderr}")
                return False
                
        except Exception as e:
            self.logger.error(f"Error extracting frames: {e}")
            return False
            
    def run_rife_interpolation(self, input_dir: Path, output_dir: Path) -> bool:
        """Run RIFE interpolation"""
        if not self.rife_path:
            self.logger.error("RIFE path not initialized")
            return False
            
        try:
            output_dir.mkdir(parents=True, exist_ok=True)
            
            # Check input frames
            input_frames = list(input_dir.glob("*.png"))
            if not input_frames:
                self.logger.error(f"No input frames found in {input_dir}")
                return False
                
            self.logger.info(f"Running RIFE on {len(input_frames)} frames")
            
            # RIFE command
            cmd = [
                self.rife_path,
                '-i', str(input_dir),
                '-o', str(output_dir),
                '-m', self.rife_model,
                '-v'
            ]
            
            result = subprocess.run(cmd, capture_output=True, text=True)
            
            if result.returncode == 0:
                output_frames = list(output_dir.glob("*.png"))
                self.logger.info(f"✓ RIFE generated {len(output_frames)} frames")
                return len(output_frames) > len(input_frames)
            else:
                self.logger.error(f"RIFE failed: {result.stderr}")
                return False
                
        except Exception as e:
            self.logger.error(f"Error running RIFE: {e}")
            return False
            
    def encode_video_from_frames(self, frames_dir: Path, output_path: Path, 
                                fps: float, start_frame: int = 0) -> bool:
        """Encode video from frame sequence"""
        try:
            output_path.parent.mkdir(parents=True, exist_ok=True)
            
            cmd = [
                'ffmpeg', '-y',
                '-r', str(fps),
                '-start_number', str(start_frame),
                '-i', str(frames_dir / '%08d.png'),
                '-c:v', 'libx265',
                '-preset', self.config['encoding']['preset'],
                '-crf', str(self.config['encoding']['crf']),
                '-pix_fmt', 'yuv420p',
                '-r', str(fps),
                str(output_path)
            ]
            
            self.logger.info(f"Encoding video: {output_path}")
            
            result = subprocess.run(cmd, capture_output=True, text=True)
            
            if result.returncode == 0 and output_path.exists():
                self.logger.info(f"✓ Video encoded: {output_path}")
                return True
            else:
                self.logger.error(f"Video encoding failed: {result.stderr}")
                return False
                
        except Exception as e:
            self.logger.error(f"Error encoding video: {e}")
            return False
            
    def cleanup_temp_dir(self, temp_dir: Path):
        """Clean up temporary directory"""
        try:
            if temp_dir.exists():
                shutil.rmtree(temp_dir)
                self.logger.info(f"✓ Cleaned up: {temp_dir}")
        except Exception as e:
            self.logger.warning(f"Failed to cleanup {temp_dir}: {e}")
            
    def process_video_segment(self, video_path: Path, output_dir: Path, 
                             segment_idx: int, start_time: float, duration: float,
                             video_info: Dict) -> Optional[Path]:
        """Process a single video segment"""
        segment_name = f"segment_{segment_idx:03d}"
        segment_temp_dir = self.temp_dir / f"{video_path.stem}_{segment_name}_temp"
        
        try:
            # Clean up any existing temp directory
            self.cleanup_temp_dir(segment_temp_dir)
            
            original_fps = video_info['fps']
            target_fps = self.config['fps_conversion']['target_fps']
            
            self.report_progress("frame_extraction", 
                               segment_idx / 10,  # Rough progress estimation
                               f"Extracting frames for segment {segment_idx + 1}")
            
            # Step 1: Extract frames for this segment
            input_frames_dir = segment_temp_dir / "input_frames"
            if not self.extract_frames_segment(video_path, input_frames_dir, 
                                             start_time, duration, original_fps):
                return None
                
            # Step 2: RIFE interpolation
            self.report_progress("rife_interpolation",
                               (segment_idx + 0.3) / 10,
                               f"AI interpolating segment {segment_idx + 1}")
            
            output_frames_dir = segment_temp_dir / "output_frames"
            if not self.run_rife_interpolation(input_frames_dir, output_frames_dir):
                return None
                
            # Step 3: Encode video
            self.report_progress("video_encoding",
                               (segment_idx + 0.6) / 10,
                               f"Encoding segment {segment_idx + 1}")
            
            if len([s for s in self.calculate_smart_segments(video_info)]) > 1:
                output_filename = f"{video_path.stem}_segment_{segment_idx+1:03d}.mp4"
            else:
                output_filename = f"{video_path.stem}_90fps.mp4"
                
            output_path = output_dir / output_filename
            
            # Calculate start frame for proper numbering
            start_frame = int(start_time * target_fps)
            
            if self.encode_video_from_frames(output_frames_dir, output_path, 
                                           target_fps, start_frame):
                # Clean up temp directory immediately after success
                self.cleanup_temp_dir(segment_temp_dir)
                return output_path
            else:
                return None
                
        except Exception as e:
            self.logger.error(f"Error processing segment {segment_idx}: {e}")
            return None
        finally:
            # Ensure cleanup even on error
            self.cleanup_temp_dir(segment_temp_dir)
            
    def convert_video_smart(self, video_path: Path, output_dir: Path) -> bool:
        """Convert video using smart segment processing"""
        self.logger.info(f"Starting smart conversion: {video_path}")
        
        # Get video information
        video_info = self.get_video_info(video_path)
        if not video_info:
            self.logger.error("Failed to get video information")
            return False
            
        self.logger.info(f"Video: {video_info['width']}x{video_info['height']} "
                        f"@ {video_info['fps']}fps, {video_info['duration']:.1f}s")
        
        # Calculate segments
        segments = self.calculate_smart_segments(video_info)
        
        self.logger.info(f"Processing {len(segments)} segments")
        
        # Process each segment
        successful_segments = []
        
        for i, (start_time, duration) in enumerate(segments):
            self.logger.info(f"\n=== Segment {i+1}/{len(segments)} ===")
            self.logger.info(f"Time: {start_time:.1f}s - {start_time + duration:.1f}s")
            
            output_path = self.process_video_segment(
                video_path, output_dir, i, start_time, duration, video_info
            )
            
            if output_path:
                successful_segments.append(output_path)
                self.logger.info(f"✓ Segment {i+1} completed: {output_path}")
            else:
                self.logger.error(f"✗ Segment {i+1} failed")
                
        # Report results
        if successful_segments:
            self.logger.info(f"\n✅ Conversion completed!")
            self.logger.info(f"Created {len(successful_segments)} segment(s):")
            for path in successful_segments:
                self.logger.info(f"  - {path}")
            return True
        else:
            self.logger.error("❌ All segments failed")
            return False


def main():
    """Test the smart converter"""
    print("Smart VR Video Converter")
    print("=" * 50)
    
    converter = SmartVRConverter(max_temp_gb=100)
    
    # Check dependencies
    if not converter.check_dependencies():
        print("❌ Missing dependencies")
        return
        
    if not converter.check_rife():
        print("❌ RIFE not available")
        return
        
    print("✅ All dependencies available")
    print(f"Max temp storage: {converter.max_temp_gb} GB")
    
    # Example usage
    # video_path = Path("E:\\Pico\\Movies\\test-video.mp4")
    # output_dir = Path("E:\\Pico\\Movies\\90fps_output")
    # converter.convert_video_smart(video_path, output_dir)

if __name__ == "__main__":
    main()