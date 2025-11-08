# VR Video FPS Converter with Resumable Support

## Overview
A powerful video conversion tool that converts VR videos from 60fps to 90fps using AI frame interpolation with **resumable conversion support**. The tool can automatically resume conversions after interruptions (power loss, system shutdown, etc.).

## Features
- **Resumable Conversion**: Automatically resume interrupted conversions
- **AI Frame Interpolation**: Using RIFE technology for smooth frame interpolation
- **Batch Processing**: Convert multiple videos in a folder
- **Progress Tracking**: Real-time progress display with detailed logging
- **Task Management**: View and manage incomplete conversion tasks
- **GUI Interface**: User-friendly graphical interface

## Quick Start

### Launch GUI
Double-click `Start_Resumable.bat` to launch the GUI application.

### Key Files
- `vr_fps_gui_resumable.py` - GUI application with resumable support
- `vr_fps_converter_resumable.py` - Command-line version with resumable support
- `resumable_converter.py` - Core resumable conversion engine
- `vr_fps_converter.py` - Base conversion engine
- `Start_Resumable.bat` - Launch GUI application

### Resumable Functionality
1. Start a conversion task
2. If interrupted (shutdown, power loss, etc.), simply restart the application
3. The tool will automatically detect incomplete tasks and offer to resume them
4. All progress is saved and restoration is precise to the conversion stage

## Usage

### GUI Mode
1. Launch the application using `Start_Resumable.bat`
2. Select input file or folder
3. Choose output directory
4. Click "Start Conversion"
5. Monitor progress in real-time
6. If interrupted, restart and resume automatically

### Command Line Mode
```bash
python vr_fps_converter_resumable.py input_video.mp4 output_folder
```

### Task Management
- **Check Incomplete Tasks**: View all resumable tasks
- **Clear Task States**: Remove completed or unwanted task records
- **Auto-Resume**: Automatic detection and resumption on startup

## Technical Details

### Conversion Stages
1. **Frame Extraction**: Extract frames from input video
2. **AI Interpolation**: Generate intermediate frames using RIFE
3. **Video Encoding**: Encode final 90fps video

### State Persistence
- Task states saved in JSON format
- Progress tracking by conversion stage
- File integrity verification
- Automatic cleanup of completed tasks

### Requirements
- Python 3.7+
- FFmpeg
- RIFE-NCNN-Vulkan
- tkinter (for GUI)

## Support
For issues or questions, check the conversion logs in the GUI or console output.

---
*VR Video Converter - Resumable Edition*