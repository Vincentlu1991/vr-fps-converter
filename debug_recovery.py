#!/usr/bin/env python3
"""
Debug version of recovery script
"""

import sys
import os
sys.path.append(os.path.dirname(__file__))

from recover_temp_videos import FrameRecoveryTool
from pathlib import Path

def debug_temp_folders():
    print("Debug: Analyzing temp folders")
    print("=" * 50)
    
    recovery_tool = FrameRecoveryTool(max_processing_gb=100)
    
    # Check if temp directory exists
    temp_dir = Path("temp_processing")
    print(f"Temp directory exists: {temp_dir.exists()}")
    print(f"Temp directory path: {temp_dir.absolute()}")
    
    if temp_dir.exists():
        print(f"Contents:")
        for item in temp_dir.iterdir():
            print(f"  - {item.name} (is_dir: {item.is_dir()})")
            print(f"    Ends with '-temp': {item.name.endswith('-temp')}")
            if item.is_dir():
                if item.name.endswith('-temp'):
                    print(f"    This matches temp folder pattern")
                    
                    # Check for input_frames
                    input_frames_dir = item / "input_frames"
                    if input_frames_dir.exists():
                        try:
                            frame_count = len([f for f in input_frames_dir.iterdir() 
                                             if f.is_file() and f.suffix.lower() == '.png'])
                            print(f"    Has {frame_count} input frames")
                        except Exception as e:
                            print(f"    Error counting frames: {e}")
                        
                    # Test the pattern matching
                    task_id = item.name.replace('-2160p_temp', '').replace('-temp', '')
                    print(f"    Extracted task_id: '{task_id}'")
    
    # Analyze using the tool
    temp_folders = recovery_tool.analyze_temp_folders()
    print(f"\nRecovery tool found {len(temp_folders)} temp folders:")
    
    for temp_info in temp_folders:
        print(f"  - {temp_info['task_id']}: {temp_info['size_gb']:.1f} GB, "
              f"recoverable: {temp_info['recoverable']}")

if __name__ == "__main__":
    debug_temp_folders()