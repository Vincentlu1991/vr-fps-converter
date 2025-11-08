#!/usr/bin/env python3
"""
Automated recovery script for temp videos
"""

import sys
import os
sys.path.append(os.path.dirname(__file__))

from recover_temp_videos import FrameRecoveryTool
import logging

def main():
    print("Automated VR Video Frame Recovery")
    print("=" * 50)
    
    # Create recovery tool with 100GB limit
    recovery_tool = FrameRecoveryTool(max_processing_gb=100)
    
    # Show current status
    from pathlib import Path
    temp_dir = Path("temp_processing")
    if temp_dir.exists():
        current_usage = recovery_tool.get_disk_usage_gb(temp_dir)
        print(f"Current temp folder usage: {current_usage:.1f} GB")
    
    print(f"Max processing limit: 100 GB")
    print("Starting automated recovery with cleanup enabled...")
    print()
    
    try:
        # Run recovery with automatic cleanup
        recovery_tool.run_recovery(
            output_dir="recovered_videos",
            cleanup_after_success=True
        )
        print("\nRecovery process completed!")
    except Exception as e:
        logging.error(f"Recovery failed: {e}")
        print(f"Recovery failed: {e}")

if __name__ == "__main__":
    main()