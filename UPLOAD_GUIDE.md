# GitHub 上传指南

## 准备工作

### 1. 创建 GitHub 仓库
1. 访问 https://github.com/new
2. 仓库名称：`vr-fps-converter` 或 `vr-video-fps-converter`
3. 描述：Professional VR video FPS converter with AI interpolation and resumable support
4. 选择 Public（公开）或 Private（私有）
5. **不要**初始化 README（我们已经有了）
6. 点击 "Create repository"

### 2. 在本地项目中初始化 Git

打开 PowerShell，切换到项目目录：

```powershell
cd "e:\编程项目\小工具\视频工具"

# 初始化 Git 仓库
git init

# 添加所有文件
git add .

# 查看将要提交的文件
git status

# 提交
git commit -m "Initial commit: VR FPS Converter with resumable support"
```

### 3. 连接到 GitHub 并推送

```powershell
# 添加远程仓库（替换 YOUR_USERNAME）
git remote add origin https://github.com/YOUR_USERNAME/vr-fps-converter.git

# 推送到 GitHub
git branch -M main
git push -u origin main
```

### 4. 上传 RIFE 模型（可选）

由于 RIFE 可执行文件较大，建议在 README 中提供下载链接，而不是直接上传到 Git：

在 README 中说明：
```markdown
**Download RIFE separately:**
1. Download `rife-ncnn-vulkan` from [releases](https://github.com/nihui/rife-ncnn-vulkan/releases)
2. Extract `rife-ncnn-vulkan.exe` to project root
3. Extract `rife-v4.6` folder to project root
```

## 文件检查清单

上传前确保这些文件存在：

- ✅ README_EN.md (重命名为 README.md)
- ✅ LICENSE
- ✅ .gitignore
- ✅ requirements.txt
- ✅ Start_Resumable.bat
- ✅ vr_fps_gui_resumable.py
- ✅ vr_fps_converter.py
- ✅ resumable_converter.py
- ✅ config.json

**排除的文件**（已在 .gitignore 中）：
- ❌ rife-ncnn-vulkan.exe（太大，用户自行下载）
- ❌ conversion_states/*.json（用户数据）
- ❌ temp_processing/（临时文件）
- ❌ *.log（日志文件）
- ❌ admin_token.txt（敏感信息）

## 重命名 README

```powershell
# 将英文版 README 设为主 README
mv README_EN.md README.md

# 如果需要保留原 README，重命名为 README_CN.md
# mv README.md README_CN.md
```

## 添加项目描述

上传后，在 GitHub 仓库页面：

1. 点击 "About" 旁的设置图标
2. 添加描述：`Professional VR video FPS converter (60fps→90fps) with AI interpolation, resumable conversion, and real-time progress monitoring`
3. 添加标签：`vr`, `video-processing`, `fps-conversion`, `ai-interpolation`, `rife`, `python`
4. 添加网站（如果有演示站点）

## 发布第一个 Release（可选）

```powershell
# 打标签
git tag -a v1.0.0 -m "First release: VR FPS Converter with resumable support"
git push origin v1.0.0
```

然后在 GitHub 上：
1. 进入 "Releases" 页面
2. 点击 "Create a new release"
3. 选择 v1.0.0 标签
4. 标题：`v1.0.0 - Initial Release`
5. 描述发布内容
6. 可以附加 RIFE 下载链接或预编译包

## 示例命令（完整流程）

```powershell
# 进入项目目录
cd "e:\编程项目\小工具\视频工具"

# 重命名 README
Rename-Item README_EN.md README.md

# 初始化 Git
git init
git add .
git commit -m "Initial commit: VR FPS Converter v1.0.0

Features:
- AI-powered frame interpolation (RIFE v4.6)
- Resumable conversion with checkpoint system
- Real-time progress monitoring
- Automatic temporary file cleanup
- VR metadata preservation (360°/180°)
- Batch processing support"

# 连接到 GitHub（替换 YOUR_USERNAME）
git remote add origin https://github.com/YOUR_USERNAME/vr-fps-converter.git

# 推送
git branch -M main
git push -u origin main

# 打标签
git tag -a v1.0.0 -m "Release v1.0.0"
git push origin v1.0.0
```

## 后续更新

当你做出修改后：

```powershell
git add .
git commit -m "描述你的修改"
git push
```

## 完成！

你的项目现在已经在 GitHub 上了！
访问：`https://github.com/YOUR_USERNAME/vr-fps-converter`
