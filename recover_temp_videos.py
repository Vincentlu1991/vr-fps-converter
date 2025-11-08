#!/usr/bin/env python3
"""
Recovery tool to convert existing temp frames to videos
And implement smart segment processing for space optimization
"""

import os
import json
import subprocess
import time
from pathlib import Path
import logging
from typing import Optional, Dict, List, Tuple
import psutil
import shutil

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('recovery.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

class FrameRecoveryTool:
    def __init__(self, temp_dir: str = "temp_processing", max_processing_gb: int = 100):
        self.temp_dir = Path(temp_dir)
        self.max_processing_gb = max_processing_gb
        self.conversion_states_dir = Path("conversion_states")
        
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
            logger.warning(f"Failed to get accurate size for {path}: {e}")
        
        # Fallback method
        total_size = 0
        try:
            for root, dirs, files in os.walk(path):
                for file in files:
                    try:
                        total_size += os.path.getsize(os.path.join(root, file))
                    except (OSError, FileNotFoundError):
                        continue
        except Exception as e:
            logger.warning(f"Fallback size calculation failed for {path}: {e}")
        
        return total_size / (1024**3)  # Convert to GB
    
    def load_conversion_state(self, task_id: str) -> Optional[Dict]:
        """Load conversion state from JSON file"""
        state_file = self.conversion_states_dir / f"{task_id}.json"
        if not state_file.exists():
            return None
        
        try:
            with open(state_file, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            logger.error(f"Failed to load state for {task_id}: {e}")
            return None
    
    def analyze_temp_folders(self) -> List[Dict]:
        """Analyze all temp folders and their recovery potential"""
        temp_folders = []
        
        if not self.temp_dir.exists():
            logger.warning(f"Temp directory {self.temp_dir} does not exist")
            return temp_folders
        
        for folder in self.temp_dir.iterdir():
            if folder.is_dir() and (folder.name.endswith('-temp') or folder.name.endswith('_temp')):
                # Extract task ID from folder name
                task_id = folder.name.replace('-2160p_temp', '').replace('_temp', '').replace('-temp', '')
                
                # Get folder size
                size_gb = self.get_disk_usage_gb(folder)
                
                # Check for input_frames
                input_frames_dir = folder / "input_frames"
                has_input_frames = input_frames_dir.exists()
                frame_count = 0
                
                if has_input_frames:
                    try:
                        frame_count = len([f for f in input_frames_dir.iterdir() 
                                         if f.is_file() and f.suffix.lower() == '.png'])
                    except Exception as e:
                        logger.warning(f"Failed to count frames in {input_frames_dir}: {e}")
                
                # Load conversion state
                state = self.load_conversion_state(task_id)
                
                # Check for output_frames (AI interpolated)
                output_frames_dir = folder / "output_frames"
                has_output_frames = output_frames_dir.exists() and any(output_frames_dir.iterdir())
                
                temp_info = {
                    'folder_path': folder,
                    'task_id': task_id,
                    'size_gb': size_gb,
                    'has_input_frames': has_input_frames,
                    'has_output_frames': has_output_frames,
                    'frame_count': frame_count,
                    'state': state,
                    'recoverable': has_input_frames and frame_count > 0,
                    'priority': self._calculate_priority(state, size_gb, frame_count)
                }
                
                temp_folders.append(temp_info)
        
        # Sort by priority (higher priority first)
        temp_folders.sort(key=lambda x: x['priority'], reverse=True)
        
        return temp_folders
    
    def _calculate_priority(self, state: Optional[Dict], size_gb: float, frame_count: int) -> float:
        """Calculate recovery priority based on completion state and resources"""
        priority = 0.0
        
        if state:
            # Higher priority for more completed stages
            stages = state.get('stages', {})
            if stages.get('frame_extraction', {}).get('status') == 'completed':
                priority += 10.0
            if stages.get('rife_interpolation', {}).get('status') in ['completed', 'running']:
                priority += 5.0
            
            # Consider video duration (longer videos might be more valuable)
            video_info = state.get('video_info', {})
            duration = video_info.get('duration', 0)
            priority += min(duration / 1000, 5.0)  # Cap at 5 points for very long videos
        
        # Factor in frame count (more frames = more work already done)
        priority += min(frame_count / 10000, 3.0)  # Cap at 3 points
        
        # Penalize very large files slightly to prefer smaller ones first
        if size_gb > 200:
            priority -= 1.0
        
        return priority
    
    def create_video_from_frames(self, frames_dir: Path, output_path: Path, 
                                 original_fps: float = 60.0, target_fps: float = 60.0,
                                 start_time: float = 0, duration: Optional[float] = None) -> bool:
        """Create video from frame sequence using FFmpeg"""
        try:
            logger.info(f"Creating video from {frames_dir} -> {output_path}")
            
            # Ensure output directory exists
            output_path.parent.mkdir(parents=True, exist_ok=True)
            
            # Build FFmpeg command for frame sequence
            cmd = [
                'ffmpeg', '-y',  # Overwrite output file
                '-r', str(original_fps),  # Input framerate
                '-i', str(frames_dir / '%08d.png'),  # Input pattern
                '-r', str(target_fps),  # Output framerate
                '-c:v', 'libx265',  # Use H.265 for better compression
                '-preset', 'medium',  # Balance speed vs compression
                '-crf', '23',  # Good quality
                '-pix_fmt', 'yuv420p',  # Compatibility
            ]
            
            # Add time range if specified
            if start_time > 0:
                # Calculate frame start number
                start_frame = int(start_time * original_fps)
                cmd.extend(['-start_number', str(start_frame)])
            
            if duration:
                # Calculate frame count
                frame_count = int(duration * original_fps)
                cmd.extend(['-frames:v', str(frame_count)])
            
            cmd.append(str(output_path))
            
            logger.info(f"Running FFmpeg: {' '.join(cmd)}")
            
            # Run FFmpeg
            process = subprocess.run(cmd, capture_output=True, text=True)
            
            if process.returncode == 0:
                logger.info(f"Successfully created video: {output_path}")
                return True
            else:
                logger.error(f"FFmpeg failed: {process.stderr}")
                return False
                
        except Exception as e:
            logger.error(f"Error creating video from frames: {e}")
            return False
    
    def get_smart_segments(self, duration: float, max_segment_duration: float = 300) -> List[Tuple[float, float]]:
        """Calculate smart video segments based on available space and duration"""
        segments = []
        
        if duration <= max_segment_duration:
            # Video is short enough, process entirely
            return [(0, duration)]
        
        # Calculate number of segments needed
        num_segments = int(duration / max_segment_duration) + 1
        actual_segment_duration = duration / num_segments
        
        for i in range(num_segments):
            start_time = i * actual_segment_duration
            end_time = min((i + 1) * actual_segment_duration, duration)
            segments.append((start_time, end_time - start_time))
        
        return segments
    
    def recover_video_from_temp(self, temp_info: Dict, output_dir: Path) -> bool:
        """Recover video from temp folder using smart segmentation"""
        try:
            folder_path = temp_info['folder_path']
            task_id = temp_info['task_id']
            state = temp_info['state']
            
            if not state:
                logger.error(f"No state information for {task_id}")
                return False
            
            video_info = state.get('video_info', {})
            original_fps = video_info.get('fps', 60.0)
            duration = video_info.get('duration', 0)
            
            if duration == 0:
                logger.error(f"No duration information for {task_id}")
                return False
            
            input_file_info = state.get('input_file', {})
            original_name = input_file_info.get('name', f'{task_id}.mp4')
            base_name = Path(original_name).stem
            
            frames_dir = folder_path / "input_frames"
            
            # Calculate size per minute of processing
            estimated_gb_per_minute = temp_info['size_gb'] / (duration / 60)
            max_segment_minutes = self.max_processing_gb / estimated_gb_per_minute
            max_segment_duration = max_segment_minutes * 60
            
            logger.info(f"Processing {task_id}: {duration:.1f}s duration, "
                       f"estimated {estimated_gb_per_minute:.1f} GB/min, "
                       f"max segment: {max_segment_duration:.1f}s")
            
            # Get smart segments
            segments = self.get_smart_segments(duration, max_segment_duration)
            
            success_count = 0
            for i, (start_time, segment_duration) in enumerate(segments):
                if len(segments) > 1:
                    output_filename = f"{base_name}_segment_{i+1:02d}.mp4"
                else:
                    output_filename = f"{base_name}_recovered.mp4"
                
                output_path = output_dir / output_filename
                
                logger.info(f"Creating segment {i+1}/{len(segments)}: "
                           f"{start_time:.1f}s - {start_time + segment_duration:.1f}s")
                
                if self.create_video_from_frames(
                    frames_dir, output_path, original_fps, original_fps,
                    start_time, segment_duration
                ):
                    success_count += 1
                    logger.info(f"Successfully created: {output_filename}")
                else:
                    logger.error(f"Failed to create segment {i+1}")
            
            return success_count > 0
            
        except Exception as e:
            logger.error(f"Error recovering video from {temp_info['task_id']}: {e}")
            return False
    
    def cleanup_temp_folder(self, folder_path: Path) -> bool:
        """Clean up temp folder after successful recovery"""
        try:
            logger.info(f"Cleaning up temp folder: {folder_path}")
            shutil.rmtree(folder_path)
            logger.info(f"Successfully cleaned up: {folder_path}")
            return True
        except Exception as e:
            logger.error(f"Failed to cleanup {folder_path}: {e}")
            return False
    
    def run_recovery(self, output_dir: str = "recovered_videos", cleanup_after_success: bool = True):
        """Main recovery process"""
        logger.info("Starting frame recovery process...")
        
        output_path = Path(output_dir)
        output_path.mkdir(parents=True, exist_ok=True)
        
        # Analyze temp folders
        temp_folders = self.analyze_temp_folders()
        
        if not temp_folders:
            logger.info("No temp folders found for recovery")
            return
        
        logger.info(f"Found {len(temp_folders)} temp folders:")
        total_size = 0
        recoverable_count = 0
        
        for temp_info in temp_folders:
            status = "✓ Recoverable" if temp_info['recoverable'] else "✗ Not recoverable"
            logger.info(f"  {temp_info['task_id']}: {temp_info['size_gb']:.1f} GB, "
                       f"{temp_info['frame_count']} frames - {status}")
            total_size += temp_info['size_gb']
            if temp_info['recoverable']:
                recoverable_count += 1
        
        logger.info(f"Total: {total_size:.1f} GB, {recoverable_count} recoverable folders")
        
        # Process recoverable folders in priority order
        recovered_count = 0
        total_space_freed = 0.0
        
        for temp_info in temp_folders:
            if not temp_info['recoverable']:
                continue
            
            logger.info(f"\n=== Processing {temp_info['task_id']} ===")
            
            try:
                # Attempt recovery
                if self.recover_video_from_temp(temp_info, output_path):
                    recovered_count += 1
                    logger.info(f"✓ Successfully recovered {temp_info['task_id']}")
                    
                    # Cleanup if requested and successful
                    if cleanup_after_success:
                        if self.cleanup_temp_folder(temp_info['folder_path']):
                            total_space_freed += temp_info['size_gb']
                            logger.info(f"✓ Freed {temp_info['size_gb']:.1f} GB")
                        else:
                            logger.warning(f"Recovery successful but cleanup failed for {temp_info['task_id']}")
                else:
                    logger.error(f"✗ Failed to recover {temp_info['task_id']}")
                    
            except Exception as e:
                logger.error(f"✗ Exception during recovery of {temp_info['task_id']}: {e}")
        
        # Summary
        logger.info(f"\n=== Recovery Summary ===")
        logger.info(f"Processed: {recovered_count}/{recoverable_count} recoverable folders")
        logger.info(f"Space freed: {total_space_freed:.1f} GB")
        logger.info(f"Recovered videos saved to: {output_path.absolute()}")

def main():
    """Main entry point"""
    print("VR Video Frame Recovery Tool")
    print("=" * 50)
    
    # Configuration
    MAX_PROCESSING_GB = 100  # Limit processing to 100GB as requested
    
    recovery_tool = FrameRecoveryTool(max_processing_gb=MAX_PROCESSING_GB)
    
    # Show current disk usage
    temp_dir = Path("temp_processing")
    if temp_dir.exists():
        current_usage = recovery_tool.get_disk_usage_gb(temp_dir)
        print(f"Current temp folder usage: {current_usage:.1f} GB")
    
    print(f"Max processing limit: {MAX_PROCESSING_GB} GB")
    print()
    
    # Ask user for confirmation
    response = input("Start recovery process? (y/N): ").lower().strip()
    if response != 'y':
        print("Recovery cancelled.")
        return
    
    # Ask about cleanup
    cleanup_response = input("Clean up temp folders after successful recovery? (Y/n): ").lower().strip()
    cleanup = cleanup_response != 'n'
    
    print("\nStarting recovery...")
    
    try:
        recovery_tool.run_recovery(cleanup_after_success=cleanup)
        print("\nRecovery process completed!")
    except KeyboardInterrupt:
        print("\nRecovery interrupted by user.")
    except Exception as e:
        logger.error(f"Recovery failed with error: {e}")
        print(f"\nRecovery failed: {e}")

if __name__ == "__main__":
    main()