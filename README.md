# AI Image Studio

基于 GPT-Image-2 的 AI 图片生成工作台，支持生成链（Generation Chain）、参考图（Reference Image）、前后对比（Before/After Compare）。

![Python 3.9+](https://img.shields.io/badge/Python-3.9+-blue)
![FastAPI](https://img.shields.io/badge/Backend-FastAPI-green)
![License](https://img.shields.io/badge/License-MIT-yellow)

---

## ✨ 功能特性

- 🎨 **AI 图片生成** — 基于 GPT-Image-2，支持文生图 + 图生图
- 🔗 **生成链** — 每次生成自动记录为链式节点，可追溯、可分支
- 🖼️ **参考图** — 支持上传本地图片或引用已生成图片作为参考
- 🔍 **前后对比** — 滑块式 Before/After 对比，直观查看变化
- 📏 **多种尺寸** — Auto / 1:1 / 3:2 / 2:3 / 2K / 自定义
- 💾 **本地存储** — 生成的图片保存在本地 output/ 目录
- 🌙 **暗色主题** — Glassmorphism 设计风格

---

## 🚀 快速开始

### 环境要求

- Python 3.9+
- pip

### 第一步：安装依赖

```bash
pip install -r requirements.txt
```

### 第二步：配置 API Key

复制环境变量模板并填写你的 API Key：

```bash
# Windows
copy .env.example .env
notepad .env

# macOS / Linux
cp .env.example .env
nano .env
```

在 `.env` 文件中填入你的 DMXAPI Key：

```
DMXAPI_KEY=sk-your-api-key-here
```

> 💡 API Key 获取：访问 [dmxapi.cn](https://www.dmxapi.cn) 注册并获取

### 第三步：启动服务

**方式一：使用启动脚本（推荐）**

```bash
# Windows
start.bat

# macOS / Linux
chmod +x start.sh
./start.sh
```

**方式二：手动启动**

```bash
# Windows
set DMXAPI_KEY=sk-your-api-key-here
python server.py

# macOS / Linux
export DMXAPI_KEY=sk-your-api-key-here
python3 server.py
```

### 第四步：打开浏览器

访问 **http://localhost:8000** 即可使用 🎉

---

## 📖 使用指南

### 基础生成

1. 在 Prompt 输入框中描述你想要的图片
2. 选择尺寸、质量、格式等参数
3. 点击 **Generate** 按钮或按 **Ctrl+Enter**
4. 等待生成完成，在右侧预览区查看

### 使用参考图（图生图）

1. 在 Reference Image 区域上传图片，或点击已生成图片的 **Use as Ref** 按钮
2. 输入描述修改意图的 Prompt
3. 点击 Generate，AI 会基于参考图生成新图

### 生成链

- 每次生成自动记录为链的一个节点
- 左侧面板展示链的时间线，点击节点可查看
- 选中某个节点后再生成，新图会作为该节点的子节点
- 支持多条链，通过下拉菜单切换

### 前后对比

- 选中一个有父节点的子节点时，右侧自动显示 Before/After 对比栏
- 拖动中间分割线查看新旧图差异
- 支持滚轮缩放对比区域

### 预览操作

- **滚轮**：缩放图片
- **双击**：1x ↔ 2x 切换
- **拖拽**：缩放后可拖动平移
- **点击**：1x 时点击打开全屏 Lightbox

---

## 🏗️ 项目结构

```
image-generater/
├── server.py                 # FastAPI 后端服务
├── requirements.txt          # Python 依赖
├── pyproject.toml            # 项目构建配置
├── .env.example              # 环境变量模板
├── .gitignore
├── start.bat                 # Windows 启动脚本
├── start.sh                  # macOS/Linux 启动脚本
├── web/
│   └── index.html            # 前端单页应用
├── src/
│   └── image_gen/            # 图片生成 SDK
│       ├── __init__.py
│       ├── client.py         # 统一客户端入口
│       ├── core/
│       │   ├── base.py       # Provider 抽象基类
│       │   ├── models.py     # Pydantic 数据模型
│       │   └── exceptions.py # 自定义异常
│       └── providers/
│           ├── dmxapi_provider.py    # DMXAPI (默认)
│           ├── openai_provider.py    # OpenAI DALL-E / GPT-Image
│           ├── stability_provider.py # Stability AI SD3
│           └── generic_provider.py   # 通用 OpenAI 兼容接口
├── examples/
│   └── demo.py               # SDK 使用示例
└── output/                   # 生成图片存放目录（自动创建）
```

---

## 🔧 SDK 单独使用

本项目内置了一个多平台图片生成 SDK，可以脱离 Web 界面单独使用：

```python
import asyncio
from image_gen.client import ImageGenClient

async def main():
    client = ImageGenClient()
    
    # 注册 DMXAPI
    client.register_dmxapi(api_key="sk-your-key")
    
    # 生成图片
    response = await client.generate(
        provider="dmxapi",
        prompt="A serene Japanese garden with cherry blossoms",
        size="1024x1024",
        quality="high",
    )
    
    for img in response.data:
        print(img.url or "Generated b64 image")
    
    await client.close()

asyncio.run(main())
```

### 多 Provider 支持

| Provider | 生成 | 编辑 | 放大 | 变体 |
|----------|------|------|------|------|
| DMXAPI (GPT-Image-2) | ✅ | ✅ | ❌ | ❌ |
| OpenAI (DALL-E 3) | ✅ | ✅ | ❌ | ❌ |
| OpenAI (DALL-E 2) | ✅ | ✅ | ❌ | ✅ |
| OpenAI (GPT-Image-1) | ✅ | ✅ | ❌ | ❌ |
| Stability AI (SD3) | ✅ | ✅ | ✅ | ❌ |
| 通用 OpenAI 兼容 | ✅ | ❌ | ❌ | ❌ |

---

## ⚙️ API 接口

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/health` | 健康检查 |
| POST | `/api/generate` | 图片生成 |
| POST | `/api/edit` | 图片编辑 |
| GET | `/api/chains` | 列出所有生成链 |
| GET | `/api/chains/{id}` | 获取链详情 |
| DELETE | `/api/chains/{id}` | 删除链 |
| GET | `/api/sizes` | 支持的尺寸列表 |

---

## ❓ 常见问题

**Q: 启动后页面显示 Offline？**
A: 检查是否设置了 `DMXAPI_KEY` 环境变量，或确认 `.env` 文件中的 Key 是否正确。

**Q: 生成很慢怎么办？**
A: GPT-Image-2 生成通常需要 10-30 秒，复杂 Prompt 可能更久。可在 server.py 中调整 `timeout` 参数。

**Q: 支持哪些图片格式？**
A: 支持 PNG、JPEG、WebP 三种输出格式。

**Q: 可以自定义 API 地址吗？**
A: 可以，修改 server.py 中的 `register_dmxapi` 调用，传入 `base_url` 参数即可对接其他 OpenAI 兼容接口。

---

## 📄 License

MIT
