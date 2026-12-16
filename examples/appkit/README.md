# 车群算力池通用应用开发者接入手册

> **目标：** 让一名只会 Python、不会 Docker 和 Kubernetes 的开发者，把自己的算法包装成一个能在车群算力池登记、调度、运行并下载产物的应用。
>
> 本手册对应平台当前通用任务 v1。第一次接入只需要完成：准备算法 → 用模板生成交接包 → 构建 ARM64 镜像 → 发布镜像 → 写 application.json → 网页登记 → 上传测试数据 → 创建任务。

## 先看最终交付物

应用开发者最终交给平台方一个目录或 ZIP：

```text
my-team-app-1.0.0/
├── application.json          # 应用登记 JSON
├── app/
│   ├── runner.py             # 容器入口
│   ├── algorithm.py          # 你的算法或适配层
│   ├── model.onnx            # 可选：模型文件
│   └── requirements.txt      # Python 依赖
├── Dockerfile                # ARM64 镜像构建文件
├── test-input.zip            # 可复现的样例输入
└── expected/                 # 样例预期结果或说明
```

如果应用开发者自己发布镜像，还提供：

```text
my-team-app-1.0.0.tar        # linux/arm64 单镜像 OCI 归档
registry-reference.txt       # 发布后返回的 @sha256 地址
```

平台登记时，`application.json` 中的 `image` 必须使用镜像仓库返回的完整 `@sha256:...` 地址。

---

## 1. 当前平台输入规则

当前通用任务 v1 的网页上传入口把数据集定义为“照片 ZIP”：

```text
input.zip
└── images/
    ├── frame_001.jpg
    ├── frame_002.jpg
    └── ...
```

规则如下：

| 项目 | 当前规则 |
|---|---|
| 文件类型 | `.jpg` / `.jpeg`，必须是有效 JPEG |
| 数量 | 1～500 张；通用任务可以单张 |
| 目录 | ZIP 内推荐唯一的 `images/` 目录 |
| 文件名 | 英文、数字、点、下划线、短横线；不要使用中文和空格 |
| 上传大小 | ZIP 不超过 2 GiB |
| 展开大小 | 不超过 4 GiB |
| 应用输入 | 容器中是 `/work/input/input_data`，原始 ZIP，不带扩展名 |

不要把模型、源码或已经生成的结果放进任务 ZIP。模型和程序跟着镜像发布，测试照片单独上传。

使用照片处理应用时，直接使用本手册附带的超分素材包里的 `05_tools/pack.py` 打包自己的照片最方便：

```bash
python3 pack.py ~/Desktop/SR-photos ~/Desktop/my-input.zip
```

> 当前 v1 的任务创建要求至少有一个 `format=dataset` 输入字段，且网页数据集入口按照片 ZIP 校验。登记契约虽然保留了 `file`、`text`、`json`、`number`、`boolean` 等格式名称，但非照片输入适配器尚未开放。新的点云、视频、普通文件适配器接入时，只需要扩展数据集适配器，不改变下面的镜像、参数、产物和调度协议。

---

## 2. 第一步：把自己的算法改成标准函数

### 2.1 逐张处理：推荐模式

适合超分、检测、分类、分割、增强、质量评估等任务。写一个 `algorithm.py`：

```python
import cv2


def process_image(image, params):
    """image 是 OpenCV BGR 的 numpy.ndarray，返回一张 uint8 图片。"""
    threshold = params['threshold']
    invert = params['invert']
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    mode = cv2.THRESH_BINARY_INV if invert else cv2.THRESH_BINARY
    _, output = cv2.threshold(gray, threshold, 255, mode)
    return output
```

平台模板会自动完成：

1. 读取任务 ZIP；
2. 逐张解码 JPEG；
3. 调用 `process_image(image, params)`；
4. 把结果写进输出 ZIP；
5. 生成 `result.json`；
6. 生成 `manifest.json`。

你只改算法函数，不处理平台 token、任务 ID、节点地址和上传接口。

### 2.2 适配已有程序

已有程序：

```python
# my_filter.py
import cv2

def brighten(photo, amount):
    return cv2.addWeighted(photo, 1, photo, 0, amount)
```

新增一个薄适配层：

```python
# algorithm.py
from my_filter import brighten

def process_image(image, params):
    return brighten(image, params['amount'])
```

这就是接入。原算法继续保持独立，`algorithm.py` 只负责把平台传入的 `image` 和 `params` 转成你原程序需要的调用形式。

### 2.3 整批处理

如果算法必须一次看到全部照片，写 `process_batch(input_dir, output_dir, params)`：

```python
import csv
import cv2


def process_batch(input_dir, output_dir, params):
    with (output_dir / 'report.csv').open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['file', 'mean_gray'])
        for path in sorted(input_dir.glob('*.jpg')):
            image = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
            writer.writerow([path.name, round(float(image.mean()), 2)])
```

模板会把 `output_dir` 中的所有结果文件压缩成 `outputs.zip`，并生成 `result.json`。

---

## 3. 第二步：写依赖、模型和 Dockerfile

### 3.1 requirements.txt

每行写一个实际使用的 Python 包：

```text
numpy==2.2.5
opencv-python-headless==4.11.0.86
onnxruntime==1.24.0
```

没有依赖就留空。模型放进应用目录，例如：

```text
app/model.onnx
```

代码固定读取自己的文件：

```python
from pathlib import Path
MODEL = Path(__file__).with_name('model.onnx')
```

代码、模型或依赖发生变化，就重新构建镜像并增加版本号：`1.0.0` → `1.1.0`。

### 3.2 Dockerfile

最小 CPU 应用的 Dockerfile：

```dockerfile
FROM python:3.12-slim-bookworm
WORKDIR /opt/app
COPY app/ /opt/app/
RUN python -m pip install --no-cache-dir --no-compile -r /opt/app/requirements.txt
RUN useradd --uid 10001 --create-home --shell /usr/sbin/nologin appuser
USER 10001:10001
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 HOME=/work TMPDIR=/tmp
ENTRYPOINT ["python3", "-u", "/opt/app/runner.py"]
```

GPU 应用需要使用与平台节点兼容的 CUDA/运行时基础镜像，并把 `resource_policy.backend` 改成 `gpu`；第一次接入建议先完成 CPU 应用闭环。

---

## 4. 第三步：用可视化助手生成交接包

本目录的 `通用应用模板/02-应用打包助手.html` 是离线页面，不上传你的代码，双击即可打开。

操作步骤：

1. 选择“逐张图片 → 黑白图”“调用已有 .py → 增亮图”或“整批照片 → CSV 表”；
2. 修改应用名称、应用 ID 和版本号；
3. 在参数区填写网页显示名、类型、默认值、范围；
4. 直接编辑 `algorithm.py`，或者选择自己电脑上的 `.py` 文件读入；
5. 在“附加文件”选择模型、Python 文件和配置文件；
6. 下载交接包 ZIP。

应用 ID 用小写英文、数字和短横线，建议格式：

```text
课题短名-算法短名
例如：perception-superres
例如：mapping-quality
```

可视化助手会生成：

```text
team-binary-1.0.0-source.zip
├── algorithm.py
└── draft.json
```

如果有模型和依赖，会同时打进 ZIP。测试照片不放进源码交接包，单独准备 `test-input.zip`。

### 参数的对应关系

JSON 里登记：

```json
"threshold": {
  "type": "integer",
  "title": "灰度阈值",
  "minimum": 0,
  "maximum": 255,
  "default": 128
}
```

代码里读取：

```python
threshold = params['threshold']
```

参数名必须完全一致：

- JSON 有、代码没有：网页有字段，但调整不影响结果；
- 代码有、JSON 没有：任务会因为“存在未登记字段”被拒绝；
- 改名时必须同时改 JSON 和代码。

---

## 5. 第四步：本地运行算法

先在本地把平台的目录协议跑通，避免把普通代码错误带到节点上。

```bash
mkdir -p work/input work/output
cp test-input.zip work/input/input_data
printf '%s\n' '{"inputs":[{"role":"input_data"}],"parameters":{"threshold":128,"invert":false}}' > work/input.json
python3 runner.py --work work
cat work/output/result.json
cat work/output/manifest.json
```

本地成功的标准：

```text
work/output/
├── outputs.zip
├── result.json
└── manifest.json
```

`manifest.json` 必须列出每个要交付的文件：

```json
{
  "files": [
    {
      "name": "outputs.zip",
      "bytes": 123456,
      "sha256": "实际文件的64位小写SHA-256"
    },
    {
      "name": "result.json",
      "bytes": 789,
      "sha256": "实际文件的64位小写SHA-256"
    }
  ]
}
```

不要手写 `bytes` 和 `sha256`，从实际文件读取生成。

---

## 6. 第五步：理解容器运行协议

平台会在容器启动前准备以下文件：

```text
/work/input/input_data     # 原始输入 ZIP，文件名没有 .zip
/work/input.json           # 参数、输入摘要、应用身份
/work/output/              # 应用写成果的位置
```

`/work/input.json` 核心结构：

```json
{
  "inputs": [
    {
      "role": "input_data",
      "filename": "photos.zip",
      "bytes": 123456,
      "sha256": "..."
    }
  ],
  "parameters": {"threshold": 128, "invert": false},
  "application": {"id": "perception-superres", "version": "1.0.0"}
}
```

应用只负责：

```text
读取 /work/input/<role>
读取 /work/input.json 的 parameters
写入 /work/output/<登记过的成果名>
写入 /work/output/manifest.json
```

平台辅助容器负责输入下载、SHA-256 校验、成果上传和最终状态确认。应用本身不需要调用平台 API，也不需要持有任何平台密钥。

入口必须使用 argv 数组：

```json
"command": ["python3", "-u", "/opt/app/runner.py"],
"args": []
```

不要写成一整行 shell 字符串：

```text
错误：python3 -u /opt/app/runner.py
```

---

## 7. 第六步：构建 Linux ARM64 镜像

平台 Thor 是 ARM64，必须明确构建 ARM64 镜像。

在安装 Docker Desktop 的 ARM64 Mac 或 ARM64 Linux 上：

```bash
IMAGE=192.168.50.104:5500/changan/perception-superres:1.0.0

docker buildx build --platform linux/arm64 --load -t "$IMAGE" .
docker save -o perception-superres-1.0.0.tar "$IMAGE"
```

如果开发机没有 Docker，把源码交接包、Dockerfile、依赖和测试输入交给平台方，由平台方在项目构建服务器制作 ARM64 OCI 归档。

平台方发布归档：

```bash
PY=/opt/homebrew/Caskroom/miniforge/base/envs/changan-platform/bin/python
ROOT=$HOME/code/changanPlatform

"$PY" "$ROOT/current/scripts/publish_oci_archive.py" \
  perception-superres-1.0.0.tar \
  https://192.168.50.104:5500 \
  changan/perception-superres \
  1.0.0 \
  --ca-cert "$ROOT/certs/registry.crt"
```

发布成功会返回：

```json
{
  "reference": "192.168.50.104:5500/changan/perception-superres@sha256:0123...abcd",
  "digest": "sha256:0123...abcd",
  "tag": "1.0.0",
  "tls_verified": true
}
```

把 `reference` 整行复制到 JSON 的 `image` 字段。不要填写 `:1.0.0`，也不要把 tar 文件 SHA-256 当作镜像 digest。

---

## 8. 第七步：填写 application.json

下面是当前平台最小可运行的完整登记配置：

```json
{
  "id": "perception-superres",
  "version": "1.0.0",
  "name": "照片超分辨率",
  "description": "读取照片ZIP，逐张执行超分并返回结果ZIP和JSON报告。",
  "status": "DRAFT",
  "architecture": "arm64",
  "image": "192.168.50.104:5500/changan/perception-superres@sha256:0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef",
  "command": ["python3", "-u", "/opt/app/runner.py"],
  "args": [],
  "input_schema": {
    "type": "object",
    "properties": {
      "input_data": {
        "type": "string",
        "format": "dataset",
        "title": "照片 ZIP"
      }
    },
    "required": ["input_data"]
  },
  "parameter_schema": {
    "type": "object",
    "properties": {
      "scale": {
        "type": "integer",
        "title": "放大倍率",
        "minimum": 2,
        "maximum": 4,
        "default": 3
      },
      "quality": {
        "type": "integer",
        "title": "JPEG 质量",
        "minimum": 70,
        "maximum": 100,
        "default": 95
      }
    },
    "required": ["scale", "quality"]
  },
  "resource_policy": {
    "backend": "cpu",
    "min_cpu_cores": 2,
    "min_gpu_count": 0,
    "min_memory_mb": 4096,
    "workspace_gb": 16,
    "max_output_bytes": 67108864
  },
  "output_schema": {
    "files": {
      "outputs.zip": "results",
      "result.json": "summary"
    },
    "required": ["outputs.zip", "result.json"],
    "protocol_version": 1
  }
}
```

### 字段怎么填

| 字段 | 填写规则 |
|---|---|
| `id` | 2–64 位小写字母、数字、下划线或短横线；同一个应用的版本共用 ID |
| `version` | 三段版本号，例如 `1.0.0`；代码、模型、依赖或入口变化就升版本 |
| `name` | 前端显示名称 |
| `description` | 输入、处理方式、产物说明，最多 500 字 |
| `status` | 第一次填 `DRAFT`；实测成功后改 `ENABLED` |
| `architecture` | Thor 应用填写 `arm64` |
| `image` | 发布返回的完整 `@sha256` 地址 |
| `command` | 容器内实际入口，非 shell 字符串 |
| `args` | 固定启动参数；没有就 `[]` |
| `input_schema` | 当前至少一个 `format=dataset` 字段，前端会按它生成输入选择 |
| `parameter_schema` | 前端参数表单；代码读取的每个参数都要登记 |
| `resource_policy` | 应用最低资源和成果配额 |
| `output_schema.files` | 文件名 → 成果角色；文件名不能包含路径分隔符 |
| `output_schema.required` | 每次任务必须生成的成果名 |

平台允许的资源范围：

```text
min_cpu_cores：1–128
min_gpu_count：0–8
min_memory_mb：256–49152
workspace_gb：1–512
max_output_bytes：1 B–16 GiB
```

应用声明的资源是最低需求。实际任务提交时，用户不能把内存调到应用最低值以下。成果总大小不能超过 `max_output_bytes`。

---

## 9. 第八步：在网页登记和启用

1. 打开 `http://127.0.0.1:8310/pool/console?page=generic-apps`；
2. 进入“任务编排与执行 → 通用应用”；
3. 点击“新建登记”；
4. 点击“导入JSON”，选择 `application.json`；
5. 检查应用 ID、版本、镜像摘要、命令、输入和成果名称；
6. 点击“登记应用”；
7. 在列表找到新应用，点击“启用”。

`DRAFT` 应用不会进入任务提交下拉框；只有状态为 `ENABLED` 才能创建通用任务。

---

## 10. 第九步：提交第一项任务

1. 打开 `http://127.0.0.1:8310/pool/console?page=tasks`；
2. 点击“新建任务”；
3. 任务类型选择“通用任务”；
4. 选择你的应用；
5. 上传 `test-input.zip`；
6. 填写 `parameter_schema` 中的参数；
7. 查看候选节点；
8. 选择自动选点，或者手动选一台显示“满足”的节点；
9. 点击“创建并运行”。

任务详情中：

- “执行信息”显示实际节点、镜像、容器和阶段；
- “事件”显示 `RUNNING`、`UPLOADING`、`FINALIZING` 等事件；
- “成果与契约”显示 `output_schema.required` 中登记的文件和下载链接。

成功标准：任务显示“已完成”，每一项必需成果都有下载链接，下载内容的 SHA-256 与平台记录一致。

---

## 11. 版本升级

代码、模型、依赖或容器入口发生变化时：

```text
1. 修改源代码或模型
2. 本地测试
3. 重新构建 linux/arm64 镜像
4. 发布新 tag
5. 获取新的 @sha256 地址
6. version 从 1.0.0 升到 1.1.0 或 2.0.0
7. 复制 application.json，更新 version 和 image
8. 用 DRAFT 登记
9. 真实 Thor 任务测试
10. 测试通过后启用新版本
```

不要让两个不同镜像共用同一个 `id + version`。

---

## 12. 错误提示与直接改法

| 提示 | 改法 |
|---|---|
| 镜像必须使用不可变摘要 | 使用发布返回的 `仓库/路径@sha256:64位小写摘要` |
| command 无效 | 改成字符串数组，不要写整行命令 |
| input_schema 至少声明一个带 format 的输入字段 | 在字段上增加 `format: dataset` |
| 至少需要一个 dataset 输入 | 保留 `input_data` 作为数据集字段 |
| parameters 存在未登记字段 | 让 JSON 和代码中的参数名完全一致 |
| 产物未登记或缺失 | manifest 文件名必须出现在 `output_schema.files` |
| 必要成果未全部生成 | 每个 `output_schema.required` 文件都要写到 `/work/output` |
| 成果摘要不一致 | 用实际文件计算 bytes 和 SHA-256 |
| 节点架构不匹配 | 用 `--platform linux/arm64` 构建，JSON 写 `arm64` |
| 应用不出现在下拉框 | 应用状态改成 `ENABLED`，关闭弹窗后重新打开 |
| 单张照片提示至少三张 | 任务类型必须选择“通用任务”，不要进入建图任务 |

---

## 13. 平台方接收清单

```text
[ ] application.json 可以解析，id/version 没有冲突
[ ] image 是平台仓库中的固定 @sha256 地址
[ ] 镜像是 linux/arm64，入口 command 在容器内存在
[ ] test-input.zip 能成功上传成数据集
[ ] 本地执行能生成 result.json 和 manifest.json
[ ] output_schema 与 manifest 文件名完全一致
[ ] resource_policy 覆盖峰值内存、临时空间和产物大小
[ ] DRAFT 登记成功
[ ] 候选节点至少有一个显示“满足”
[ ] 真实 Thor 任务成功
[ ] 下载产物、数量、尺寸和 SHA-256 核对完成
[ ] 核验完成后改为 ENABLED
```

应用开发者不需要平台 token、K3s kubeconfig、Thor 登录密码、节点内部地址或 sidecar API。应用只实现文件输入、参数读取、文件输出和 manifest。

---

## 14. 现成模板和超分完整案例

本交付目录中的 `通用应用模板/` 含：

```text
02-应用打包助手.html       # 双击打开的可视化打包页面
runner.py                  # 标准运行器
build.py                   # 构建并校验 ARM64 应用镜像
samples/algorithm.py       # 逐张图例子
samples/my_filter.py       # 已有程序例子
samples/wrapper.py         # 适配层例子
samples/batch.py           # 整批处理例子
```

完整的超分应用仍在：

[超分应用实操素材包](/Users/eins/研三上/长安汽车项目/deliverables/超分应用实操_20261215/SR-Kit-20261215.zip)

它展示了：模型放进镜像、逐张推理、参数配置、单张和批量输入、前端注册、自动/手动选点、产物 ZIP、JSON 报告和下载验证。
