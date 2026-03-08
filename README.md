# weather_forecast_comprehensive

一个基于 Open-Meteo API 的 Python 天气预报脚本，用来生成较完整的天气报告。

它支持：
- 当前天气
- 最多 16 天预报（默认 7 天）
- 未来 24 小时逐小时预报
- 重点天气预警
- 空气质量摘要与污染物分项
- 敏感人群提示
- 文本、Markdown、JSON 多格式输出

## 项目文件

- `weather_forecast_comprehensive.py`：主程序
- `test_weather_forecast_comprehensive.py`：单元测试
- `requirements.txt`：项目运行依赖
- `weather_report.txt` / `weather_report.md` / `weather_report.json`：示例输出文件

## 环境要求

- Python 3.10+
- 依赖库：`requests`
- 运行时需要联网访问：
  - Open-Meteo Forecast API
  - Open-Meteo Air Quality API

## 安装

先创建并启用虚拟环境，然后通过 `requirements.txt` 安装依赖：

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

## 快速开始

直接运行脚本：

```powershell
python .\weather_forecast_comprehensive.py
```

默认配置：
- 纬度：`43.65`
- 经度：`-79.38`
- 时区：`America/Toronto`
- 预报天数：`7`

## 命令行参数

```text
--lat      纬度
--lon      经度
--days     预报天数，范围 1-16
--json     保存原始 API 数据到 JSON 文件
--output   保存报告文件，既可传完整文件名，也可传基础名称
--format   输出格式：all / txt / md / json
--quiet    只保存文件，不在控制台打印完整报告
```

## 使用示例

### 1. 输出默认天气报告到控制台

```powershell
python .\weather_forecast_comprehensive.py
```

### 2. 指定坐标和预报天数

```powershell
python .\weather_forecast_comprehensive.py --lat 31.23 --lon 121.47 --days 5
```

### 3. 保存原始 API 数据

```powershell
python .\weather_forecast_comprehensive.py --json raw_weather.json --quiet
```

### 4. 一次生成 txt / md / json 三种报告

```powershell
python .\weather_forecast_comprehensive.py --output weather_report --format all --quiet
```

这条命令会生成：
- `weather_report.txt`
- `weather_report.md`
- `weather_report.json`

### 5. 只生成 Markdown 报告

```powershell
python .\weather_forecast_comprehensive.py --output weather_report --format md --quiet
```

## 输出内容说明

程序生成的完整报告通常包含以下部分：
- 重点预警
- 当前天气状况
- 污染物分项
- 敏感人群提示
- 每日预报
- 24 小时预报
- 天气建议

其中：
- `--json` 输出的是原始天气数据
- `--output --format json` 输出的是结构化报告 JSON

## 运行测试

项目使用标准库 `unittest`，测试中会对网络请求做 mock，不依赖真实 API 返回。

```powershell
python -m unittest -v
```

## 注意事项

- `--days` 只能在 `1` 到 `16` 之间。
- 纬度必须在 `-90` 到 `90` 之间。
- 经度必须在 `-180` 到 `180` 之间。
- 如果空气质量接口暂时不可用，主天气报告仍会继续生成，但相关空气质量内容可能为空。
- 控制台若不支持部分 Unicode/emoji，程序内部已做兼容处理，但显示效果仍取决于终端字体与编码。

## 数据来源

- Open-Meteo Forecast API
- Open-Meteo Air Quality API
