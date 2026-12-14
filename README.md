# Beikao-AI

面向 Android「备考通」刷题场景的个人学习辅助原型。第一版实现 ADB 连接检查、屏幕截图、OCR 文字识别、本地错题本，以及需要人工确认才执行的单次滑动手势。

> 安全原则：当前版本不会自动选择答案，也不会自动连续答题。AI 答案建议尚未接入，程序不会编造答案。请先核对识别结果和解析，再自行操作 App。

## 目录

- `main.py`：命令行入口
- `config.py`：本机路径与手势坐标
- `automation/adb.py`：ADB 连接检查和截图
- `automation/gesture.py`：显式确认后执行滑动，支持只读预览
- `recognition/ocr.py`：Tesseract OCR、语言检测和本地图片识别
- `answer/solver.py`：后续 AI 分析接口
- `database/questions.py`：SQLite 错题本

## Android / Termux 环境

在 Android 手机上安装 Termux，然后执行：

```bash
pkg update && pkg upgrade
pkg install python android-tools tesseract git curl
```

在系统设置中开启开发者选项和无线调试。根据无线调试页面显示的地址、端口，在 Termux 中配对并连接：

```bash
adb pair 手机显示的IP:配对端口
adb connect 手机显示的IP:连接端口
adb devices
```

配对码只在 Termux 提示时输入，不要分享配对码、密码或 API Key。

### 安装简体中文 OCR 语言包

若 `tesseract --list-langs` 没有 `chi_sim`，Termux 仓库暂时没有该语言包时，可以从 Tesseract 官方 `tessdata_fast` 仓库下载：

```bash
mkdir -p "$PREFIX/share/tessdata"
curl -L --fail --show-error "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/main/chi_sim.traineddata" -o "$PREFIX/share/tessdata/chi_sim.traineddata"
tesseract --list-langs
```

列表中应出现 `chi_sim`。若下载中断，请重新执行 curl 命令；不要把语言文件、截图或答题数据提交到仓库。

## 获取项目与运行

在 Termux 中进入你想存放项目的目录，执行：

```bash
git clone https://github.com/yliu00900-code/Beikao-AI.git
cd Beikao-AI
python main.py check
python main.py doctor
```

`python main.py doctor` 会只读检查 ADB 连接、屏幕分辨率和 Tesseract 中文语言包；不会控制手机。

## 常用命令

```bash
python main.py screenshot
python main.py ocr
python main.py add-wrong --question "示例题目" --answer "C" --note "复习知识点"
python main.py list-wrong
python main.py swipe-next --dry-run
```

截图保存到本地 `captures/latest.png`；程序会先写入临时文件并检查 PNG 文件头，成功后才替换这张截图，因此 ADB 失败或返回无效数据时会保留上一张有效截图。错题数据库保存在本地 `data/questions.db`。OCR 识别需要 Tesseract 语言数据；默认优先使用 `chi_sim+eng`。若尚未安装中文包，会提示并临时用 `eng`，但中文识别准确度可能很低。可以显式指定语言：

```bash
python main.py ocr --lang chi_sim+eng
```

### 识别手机里已有的图片

先在 Termux 执行一次：

```bash
termux-setup-storage
```

授权后可以对 Downloads 中的图片进行 OCR，不需要连接 ADB：

```bash
python main.py ocr --image ~/storage/downloads/question.png --lang chi_sim+eng
```

若同时连接多台设备，截图/OCR 必须指定设备序列号（可先执行 `adb devices` 查看）：

```bash
python main.py screenshot --device 设备序列号
python main.py ocr --device 设备序列号
```

### 滑动操作安全说明

**先预览，再决定是否执行。** 预览命令只读取 ADB 设备列表并显示目标设备、起点/终点坐标和持续时间，不会触摸屏幕：

```bash
python main.py swipe-next --dry-run
```

如果连接了多台设备，必须指定预览目标：

```bash
python main.py swipe-next --dry-run --device 设备序列号
```

**重要：滑动坐标默认未校准，程序默认禁止实际滑动。** 先运行 `python main.py doctor` 查看屏幕分辨率，再根据当前设备核对 `config.py` 中的四个坐标。确认坐标适合当前屏幕后，才手动打开 `automation/gesture.py`，将文件顶部的 `SWIPE_COORDINATES_CALIBRATED = False` 改为 `True`。换设备或屏幕方向/分辨率变化后，应重新校准并恢复为 `False`，直到再次核对。

即使标记为已校准，执行仍必须由用户明确添加 `--confirm`：

```bash
python main.py swipe-next --device 设备序列号 --confirm
```

只有一台设备时可省略 `--device`。不加 `--confirm` 时程序会拒绝执行；多设备未指定 `--device` 时也会拒绝执行。若同时提供 `--dry-run` 和 `--confirm`，**只会预览，不会触摸屏幕**。程序不会自动选择答案或连续答题。

### 保存 OCR 识别结果（仅本机）

默认只在终端显示识别文字，不会自动保存。若希望保留本次结果，可以添加 `--save`：

```bash
python main.py ocr --save
```

默认保存到 `data/ocr/`，文件名带时间戳；该目录已在 `.gitignore` 中忽略，不会被 Git 正常提交。识别手机已有图片时也可以保存：

```bash
python main.py ocr --image ~/storage/downloads/question.png --save
```

也可以指定保存位置，提供 `--output` 后会自动保存：

```bash
python main.py ocr --image ~/storage/downloads/question.png --output ~/storage/downloads/识别结果.txt
```

如果目标文件已经存在，程序会拒绝覆盖。OCR 文本可能包含题目或个人答题信息，请只保存在自己的手机中，不要上传到公开仓库。

### 人工核对后保存到错题本

识别并保存 OCR 文本后，可以运行：

```bash
python main.py review-ocr
```

默认会读取 `data/ocr/` 中最新的 `ocr_*.txt` 文件。若 OCR 文本保存在其他位置，可指定文件：

```bash
python main.py review-ocr --file ~/storage/downloads/识别结果.txt
```

程序会先显示 OCR 原文，再让你修改题目内容、手动填写答案/记录和复习笔记。最后必须输入 `yes` 才会写入本机 SQLite 错题本；输入 `q` 可提前取消，其他确认内容均不会保存。答案不会自动生成，也不会触碰手机屏幕。

## 测试

```bash
python -m unittest discover -s tests -v
```

## 已知限制与下一步

- ADB 无线调试需要手机系统支持，且每次连接状态可能变化。
- 滑动坐标默认未校准；校准状态需由用户在核对当前屏幕后手动启用。
- OCR 识别结果需要人工检查；复杂题目、图片和公式可能识别不准。
- AI 解析尚未接入；下一步再加入可审阅的 AI 解析、题目去重和错题复习功能。

## 隐私

不要把截图、个人答题数据、账号信息、配对码或密钥提交到公开仓库。公开仓库只保存程序代码。
