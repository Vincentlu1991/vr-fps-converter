#!/usr/bin/env python3
"""
Direct recovery script - simplified version
"""

import os
import json
import subprocess
from pathlib import Path
import shutil
import logging

# Setup logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

def get_disk_usage_gb(path):
    """Get directory size in GB using os.path.getsize"""
    total_size = 0
    try:
        for root, dirs, files in os.walk(path):
            for file in files:
                try:
                    total_size += os.path.getsize(os.path.join(root, file))
                except (OSError, FileNotFoundError):
                    continue
    except Exception as e:
        logger.warning(f"Error calculating size for {path}: {e}")
    
    return total_size / (1024**3)  # Convert to GB

def create_video_from_frames(frames_dir, output_path, fps=60.0):
    """Create video from frame sequence"""
    try:
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        
        cmd = [
            'ffmpeg', '-y',  # Overwrite output file
            '-r', str(fps),  # Input framerate
            '-i', os.path.join(frames_dir, '%08d.png'),  # Input pattern
            '-c:v', 'libx265',  # Use H.265
            '-preset', 'medium',  # Balance speed vs compression
            '-crf', '23',  # Good quality
            '-pix_fmt', 'yuv420p',  # Compatibility
            str(output_path)
        ]
        
        logger.info(f"Creating video from {frames_dir} -> {output_path}")
        
        result = subprocess.run(cmd, capture_output=True, text=True)
        
        if result.returncode == 0:
            logger.info(f"✓ Successfully created video: {output_path}")
            return True
        else:
            logger.error(f"FFmpeg failed: {result.stderr}")
            return False
            
    except Exception as e:
        logger.error(f"Error creating video: {e}")
        return False

def process_temp_folder(temp_folder_path, output_dir):
    """Process a single temp folder"""
    temp_folder = Path(temp_folder_path)
    task_id = temp_folder.name.replace('-2160p_temp', '').replace('_temp', '')
    
    logger.info(f"Processing temp folder: {task_id}")
    
    # Check for input frames
    input_frames_dir = temp_folder / "input_frames"
    if not input_frames_dir.exists():
        logger.error(f"No input_frames directory found in {temp_folder}")
        return False
    
    # Count frames
    frame_files = list(input_frames_dir.glob("*.png"))
    if not frame_files:
        logger.error(f"No PNG frames found in {input_frames_dir}")
        return False
    
    logger.info(f"Found {len(frame_files)} frames")
    
    # Load conversion state to get original info
    state_file = Path("conversion_states") / f"{task_id}.json"
    fps = 60.0  # Default
    
    if state_file.exists():
        try:
            with open(state_file, 'r') as f:
                state = json.load(f)
                video_info = state.get('video_info', {})
                fps = video_info.get('fps', 60.0)
                
                # Get original filename
                input_file_info = state.get('input_file', {})
                original_name = input_file_info.get('name', f'{task_id}.mp4')
                base_name = Path(original_name).stem
        except Exception as e:
            logger.warning(f"Could not load state for {task_id}: {e}")
            base_name = task_id
    else:
        base_name = task_id
    
    # Create output video
    output_filename = f"{base_name}_recovered.mp4"
    output_path = Path(output_dir) / output_filename
    
    if create_video_from_frames(str(input_frames_dir), str(output_path), fps):
        # Calculate space to free
        folder_size_gb = get_disk_usage_gb(temp_folder)
        logger.info(f"✓ Video created successfully: {output_path}")
        logger.info(f"Can free {folder_size_gb:.1f} GB by cleaning up {temp_folder}")
        
        # Ask about cleanup
        response = input(f"Delete temp folder {temp_folder.name} to free {folder_size_gb:.1f} GB? (Y/n): ").lower().strip()
        if response != 'n':
            try:
                shutil.rmtree(temp_folder)
                logger.info(f"✓ Cleaned up {temp_folder} - freed {folder_size_gb:.1f} GB")
                return True
            except Exception as e:
                logger.error(f"Failed to cleanup {temp_folder}: {e}")
                return False
        else:
            logger.info(f"Kept temp folder: {temp_folder}")
            return True
    else:
        logger.error(f"Failed to create video for {task_id}")
        return False

def main():
    print("Simple VR Video Recovery Tool")
    print("=" * 50)
    
    # Check temp_processing directory
    temp_dir = Path("temp_processing")
    if not temp_dir.exists():
        print("❌ temp_processing directory not found")
        return
    
    # Find temp folders
    temp_folders = []
    for item in temp_dir.iterdir():
        if item.is_dir() and ('_temp' in item.name or item.name.endswith('temp')):
            temp_folders.append(item)
    
    if not temp_folders:
        print("❌ No temp folders found")
        return
    
    print(f"Found {len(temp_folders)} temp folders:")
    total_size = 0
    
    for folder in temp_folders:
        size_gb = get_disk_usage_gb(folder)
        total_size += size_gb
        print(f"  - {folder.name}: {size_gb:.1f} GB")
    
    print(f"Total size: {total_size:.1f} GB")
    print()
    
    # Create output directory
    output_dir = "recovered_videos"
    os.makedirs(output_dir, exist_ok=True)
    
    # Process each folder
    successful_count = 0
    for folder in temp_folders:
        print(f"\n=== Processing {folder.name} ===")
        if process_temp_folder(folder, output_dir):
            successful_count += 1
    
    print(f"\n=== Summary ===")
    print(f"Successfully processed: {successful_count}/{len(temp_folders)} folders")
    print(f"Recovered videos saved to: {Path(output_dir).absolute()}")

if __name__ == "__main__":
    main()