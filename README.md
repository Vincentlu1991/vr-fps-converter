# VR Video FPS Converter - Resumable Edition

A professional VR video frame rate conversion tool that intelligently upgrades 60fps videos to 90fps using AI interpolation, with resumable conversion support and real-time progress monitoring.

[![Python](https://img.shields.io/badge/Python-3.7+-blue.svg)](https://www.python.org/downloads/)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![RIFE](https://img.shields.io/badge/AI-RIFE--v4.6-orange.svg)](https://github.com/nihui/rife-ncnn-vulkan)

## 🌟 Key Features

### 🎯 AI-Powered Interpolation
- **RIFE Deep Learning Model**: State-of-the-art frame interpolation technology
- **High Quality Output**: Generates smooth intermediate frames with minimal artifacts
- **2160p Support**: Handles high-resolution VR content efficiently

### 🔄 Resumable Architecture
- **Automatic Checkpoint System**: Save conversion state at each stage
- **Crash Recovery**: Resume from interruption point without reprocessing
- **Smart State Management**: JSON-based progress tracking

### 📊 Real-Time Progress Monitoring
- **Three-Stage Pipeline**: Frame extraction → AI interpolation → Video encoding
- **Live Frame Counter**: Monitor interpolation progress (e.g., 2534/7200 frames)
- **Accurate ETA**: Calculate remaining time based on current speed
- **Detailed Progress Bar**: Visual feedback for each processing stage

### 💾 Intelligent Storage Management
- **Auto-Cleanup**: Delete temporary frames immediately after each stage
- **Space Efficient**: Minimize disk usage during long conversions
- **Safe Deletion**: Only remove files after successful stage completion

### 🎬 VR Format Support
- **360° Videos**: Full spherical VR content
- **180° Videos**: Half-spherical VR content
- **Metadata Preservation**: Maintain VR projection information

## 🚀 Quick Start

### Prerequisites

1. **Python 3.7+**
2. **FFmpeg**: Install from [ffmpeg.org](https://ffmpeg.org/download.html)
3. **RIFE-NCNN-Vulkan**: Download from [GitHub](https://github.com/nihui/rife-ncnn-vulkan/releases)

### Installation

```bash
# Clone the repository
git clone https://github.com/Vincentlu1991/vr-fps-converter.git
cd vr-fps-converter

# Install Python dependencies
pip install -r requirements.txt

# Place RIFE executable
# Copy rife-ncnn-vulkan.exe to the project directory
# Copy rife-v4.6 folder (model files) to the project directory
```

### Usage

#### Windows
```bash
# Double-click to launch GUI
Start_Resumable.bat

# Or use command line
python vr_fps_gui_resumable.py
```

#### GUI Operation
1. **Select Input**: Choose single file or folder for batch processing
2. **Set Output Directory**: Specify where to save converted videos
3. **Optional Clipping**: Set start time and duration for video clips
4. **Start Conversion**: Click "Start Conversion" button
5. **Monitor Progress**: Watch real-time frame interpolation progress

## 📁 Project Structure

```
vr-fps-converter/
├── Start_Resumable.bat           # Windows launcher
├── vr_fps_gui_resumable.py       # GUI application
├── vr_fps_converter.py           # Core conversion engine
├── resumable_converter.py        # Resumable logic
├── config.json                   # Configuration file
├── conversion_states/            # Saved conversion states
│   └── *.json                    # Individual task states
├── temp_processing/              # Temporary frame storage
│   └── *_temp/
│       ├── input_frames/         # Extracted frames
│       └── output_frames/        # Interpolated frames
├── rife-ncnn-vulkan.exe         # RIFE executable
└── rife-v4.6/                    # RIFE model files
    ├── flownet.param
    └── flownet.bin
```

## 🔧 Configuration

Edit `config.json` to customize:

```json
{
  "encoding": {
    "crf": 18,
    "preset": "medium"
  },
  "fps_conversion": {
    "source_fps": 60,
    "target_fps": 90,
    "multiplier": 1.5
  },
  "rife": {
    "model": "rife-v4.6",
    "gpu_threads": "1:2:2"
  },
  "processing": {
    "max_workers": 1,
    "temp_dir": "temp_processing",
    "cleanup_temp": true
  }
}
```

## 💡 Technical Details

### Processing Pipeline

```
1. Frame Extraction (20%)
   ├── FFmpeg extracts frames from video
   ├── Save as PNG files
   └── Store original video metadata

2. AI Interpolation (65%)
   ├── RIFE analyzes motion between frames
   ├── Generate intermediate frames (2x interpolation)
   ├── Real-time progress monitoring
   └── Auto-delete input frames after completion

3. Video Encoding (15%)
   ├── Combine frames into H.265/MP4
   ├── Apply VR metadata
   ├── Optimize for web playback
   └── Auto-delete output frames after completion
```

### Resumable Logic

The system saves state after each stage:

```json
{
  "task_id": "a2cddd080de9",
  "input_file": "video.mp4",
  "current_stage": "rife_interpolation",
  "progress": 45.2,
  "stages": {
    "frame_extraction": {"status": "completed"},
    "rife_interpolation": {"status": "in_progress"},
    "video_encoding": {"status": "pending"}
  }
}
```

If interrupted, restart the program and click "Check Incomplete Tasks" to resume.

## 🎯 Use Cases

- **VR Content Creators**: Enhance video smoothness for better viewer experience
- **Game Recording**: Convert 60fps VR gameplay to 90fps
- **360° Tourism Videos**: Professional frame rate upgrade
- **Training Simulations**: High-quality VR content production

## 📈 Performance

**Example: 2160p VR Video (60 seconds)**
- Input: 3600 frames @ 60fps
- Output: 7200 frames @ 90fps (RIFE 2x interpolation, adjust to 5400 frames @ 90fps)
- Processing Time: ~2-3 minutes (NVIDIA RTX 3060)
- Disk Usage: Minimal (auto-cleanup enabled)

## 🐛 Troubleshooting

### RIFE Path Not Initialized
```
Error: ❌ RIFE path not initialized
Solution: Ensure rife-ncnn-vulkan.exe is in the project directory
```

### Out of Memory
```
Solution: Reduce resolution or process shorter clips
```

### Incomplete Task Recovery
```
1. Click "Check Incomplete Tasks"
2. Select task from list
3. System automatically resumes from last checkpoint
```

## 🤝 Contributing

Contributions are welcome! Please feel free to submit a Pull Request.

1. Fork the repository
2. Create your feature branch (`git checkout -b feature/AmazingFeature`)
3. Commit your changes (`git commit -m 'Add some AmazingFeature'`)
4. Push to the branch (`git push origin feature/AmazingFeature`)
5. Open a Pull Request

## 📝 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## 🙏 Acknowledgments

- [RIFE](https://github.com/nihui/rife-ncnn-vulkan) - AI frame interpolation engine
- [FFmpeg](https://ffmpeg.org/) - Video processing framework
- Python community for excellent libraries

## 📧 Contact

- GitHub: [@Vincentlu1991](https://github.com/Vincentlu1991)
- Issues: [Report Bug](https://github.com/Vincentlu1991/vr-fps-converter/issues)

---

**Note**: This tool is designed for personal and educational use. Please respect copyright laws when processing video content.
