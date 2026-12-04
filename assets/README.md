# UEMCP 品牌素材

UEMCP 的标志是一只 **3D 软萌盲盒风猫头鹰**，站在发光的玻璃立方体（Unreal 编辑器）上，
旁边一颗 AI 神经光球由光弧相连——「AI ↔ UE 编辑器桥接」一眼可辨。
形象为用户批准的 `01-blindbox` 方向（2026-12-01），母版见
`../UEMCPBridge/Resources/Icon-Master-1328.png`（插件图标 `Icon128.png` 同源）。
全部图形为自有/委托生成素材，不含任何第三方商标元素。

## 文件

| 文件 | 规格 | 用途 |
| --- | --- | --- |
| `logo.svg` | 512×512 viewBox，SVG 容器内嵌位图 lockup（猫头鹰圆角徽章 + UEMCP 字标，Ink 字色） | 主标志矢量容器（备用；GitHub 会 sanitize SVG） |
| `logo-on-dark.svg` | 同上，Paper 字色 | 主标志深色背景适配版 |
| `lockup-light.png` | 512×512 PNG（RGBA，透明底） | **README 首页浅色模式主标志**（徽章+字标） |
| `lockup-dark.png` | 512×512 PNG（RGBA，透明底） | **README 首页深色模式主标志** |
| `logo-mark.svg` | 512×512 viewBox，仅圆角徽章 | favicon / 应用图标 |
| `logo-512.png` | 512×512 PNG（RGBA，圆角外透明） | 徽章位图，文档/商店页/幻灯片 |
| `logo-128.png` | 128×128 PNG（RGBA） | 徽章小尺寸位图 |
| `social-preview.png` | 1280×640 PNG（RGB，navy 底 + 徽章 + 字标 + 标语） | GitHub Social Preview / 文章头图 |
| `render-logo.py` | Python 3 + Pillow | 从母版重绘全部 PNG/SVG，保证可复现 |

猫头鹰是 3D 渲染位图，无法诚实矢量化；三个 SVG 为**自包含容器**（base64 内嵌 PNG，
无外部引用、无 `<text>`、不依赖字体），字标由 Pillow 以系统粗黑体渲染进位图。

## 色值

| 名称 | HEX | 用途 |
| --- | --- | --- |
| Ink / Navy | `#0B1220` | 浅色面字标；社交图与徽章底色 |
| Paper | `#F7F9FC` | 深色面字标与社交图主文字 |
| Accent | `#22D3EE` | 社交图强调线；徽章内玻璃立方体辉光 |
| Slate | `#7C8CA6` | 社交图副标题辅助文字 |

徽章本体为 navy 底 + cyan/violet 轮廓光，**在浅色与深色页面背景下都成立**
（圆角徽章自带底色，不依赖页面背景）。

## 再生成

```bash
python assets/render-logo.py
```

仅依赖 Pillow；母版路径相对本目录固定。修改形象时先换母版再重跑，不要手改产物。