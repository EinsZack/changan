# 把照片超分应用交给 Thor 运行

**第一次，只做 01–05。** 从这台 Mac 进入平台，自己登记一个新应用，上传一张猫的模糊照片，拿回一张 450 × 300 的 JPEG。第二次只换输入，运行三张照片。不用装 Docker、下载模型、登录车端或训练网络。

本教程对应 2026-12-15 的实验室环境：Mac 运行平台和镜像仓库；任一台合格的 Thor 运行独立的 Linux ARM64 容器。请保持 Mac 联网且不休眠。实测登记是 `verify-photo-sr-x3`，留给你的 **`my-photo-sr-x3` 尚未预先登记**。两个登记使用相同镜像，任务和结果各自独立。

> 先分清三个文件：**发布**用 `01_image/photo-sr-x3.tar`，**登记**用 `02_register/photo-sr-x3.json`，**运行**用 `03_inputs/single.zip`。不要把整个素材包、镜像或源码作为任务输入。不要把模型单独上传给平台。

## 01 · 打开素材包，检查环境

本机已放好解压版。在 Mac 上按 ⌘ 空格，搜索「终端」并打开。整块复制下面的命令，按回车。**后续命令在这一个终端窗口执行**，每换窗口都要重新执行这段。

```bash
KIT="$HOME/研三上/长安汽车项目/deliverables/超分应用实操_20261215/SR-Kit"
ROOT="$HOME/code/changanPlatform"
PY="/opt/homebrew/Caskroom/miniforge/base/envs/changan-platform/bin/python"
cd "$KIT" && pwd
```

如果只拿到总 ZIP：在 Finder 双击 `SR-Kit-20261215.zip`，打开解出的 `SR-Kit`。把上面第一行改成 `KIT="$HOME/Downloads/SR-Kit"`（假定解压到下载目录），或输入 `KIT=` 后将实际目录拖入终端再回车。`pwd` 输出的末尾应为 `SR-Kit`。目录中应直接看到 `01_image` 等文件夹。

```bash
cd "$KIT" && shasum -a 256 -c SHA256SUMS
```

每个文件都应显示 `OK`。如出现 `FAILED`，不要继续发布，改用原始包。首次核验后不要改随包文件。运行生成的个人文件放在桌面或下载目录，不影响核验。

```bash
"$PY" 05_tools/check.py
```

应看到 `管理端 ok`、至少一个在线且启用的节点，以及仓库 TLS 正常或待发布。**本机已经有验收用镜像**，看到“镜像摘要与登记 JSON 一致”是正常的，表示镜像已经可用，不代表你登记过应用。若同名版本已存在，跳过重复登记；已启用时可直接做 04。检查报错则先看 09。

## 02 · 把运行镜像发布到本机仓库

这是应用团队交付给平台的运行环境，含 Python、NumPy、OpenCV、模型和入口程序。**每个镜像版本做一次**。如果 01 已确认摘要一致，可直接进入 03；想完整练习发布，也可以对同一摘要再执行一次。若检查提示同名标签内容不同，不要覆盖。

```bash
"$PY" "$ROOT/current/scripts/publish_oci_archive.py" \
  "$KIT/01_image/photo-sr-x3.tar" \
  https://192.168.50.104:5500 changan/photo-sr-x3 1.0.0 \
  --ca-cert "$ROOT/certs/registry.crt"
```

```bash
"$PY" 05_tools/check.py --published
```

第一段输出要有 `tls_verified: true`，第二段应确认摘要一致。登记 JSON 已填写完整 `image`，无需手抄。`registry.crt` 是签发证书的 CA，不能用以 IP 命名的站点证书代替。不要用 `-k` 绕过验证。镜像地址使用 Thor 可访问的 `192.168.50.104`，不是 `127.0.0.1`。

## 03 · 在网页登记并启用自己的应用

```bash
open "$KIT/02_register"
open 'http://127.0.0.1:8310/pool/console?page=generic-apps'
```

1. 在 [通用应用登记](http://127.0.0.1:8310/pool/console?page=generic-apps) 页确认左侧是「任务编排与执行 → 通用应用」。点 **新建登记**，右侧应是「登记新应用」，不是「编辑应用版本」。不要点已有的“验收用”应用来修改它。
2. 滚到右侧配置框下方，点 **导入JSON**。选择刚打开文件夹里的 `photo-sr-x3.json`。Mac 选文件时可以按 ⇧⌘G，粘贴文件夹路径，或直接把 Finder 中的文件拖到选择窗口定位。
3. 确认 `id` 为 `my-photo-sr-x3`、`name` 为「我的照片超分 ×3」、版本 `1.0.0`、状态 `DRAFT`。**导入只把内容放到编辑框，尚未保存。** 导入没有反应时执行下方备用命令，再点配置框，⌘A、⌘V 替换全部文本。
4. 点 **登记应用**，在「已登记应用」里找到 `my-photo-sr-x3`，点这一行的 **启用**。看到「已启用」才算完成。不要再点同位置的「停用」。如果已存在同 ID、同版本，先核对再使用，不要再次登记覆盖。

```bash
pbcopy < "$KIT/02_register/photo-sr-x3.json"
```

上面这条仅用于不能导入时。完成登记后可以再次执行 `"$PY" 05_tools/check.py --published`，此时应出现 `my-photo-sr-x3 ENABLED`。

## 04 · 提交第一张照片

```bash
open "$KIT/03_inputs"
open 'http://127.0.0.1:8310/pool/console?page=tasks'
```

打开 [任务中心](http://127.0.0.1:8310/pool/console?page=tasks)，点 **新建任务**。弹窗默认是视频分析，先切换任务类型，再选应用。按以下顺序填写：

| 界面字段 | 第一次怎么填 |
|---|---|
| 任务类型 | 选择「通用任务」 |
| 已登记应用 | 选择 **我的照片超分 ×3 v1.0.0**，不要保留默认的建图应用，也不要选“验收用” |
| 任务名称 | `我的超分测试-单张` |
| 输入数据 → 照片 ZIP | 点「上传ZIP」，选 `03_inputs/single.zip`，不要解压。等下拉框选中 `single.zip · 1 张` |
| 输出 JPEG 质量 | 输入 `89`，方便在结果中核对。它只改变压缩质量，不改变放大倍率 |
| 内存预算 / 工作空间 | 保持 `4096` MiB 和 `16` GiB |
| 调度算法 / 节点 | 「资源与网络感知」和「自动选点」。至少有一台节点显示「满足」 |

点一次 **创建并运行**。页面应跳到任务详情。记下地址栏 `task=` 之后的 `task_…`，不要把 `try_…` 当成任务 ID。切到「执行信息」看节点，切到「事件」看执行记录。首次拉取镜像可能多花一些时间。**一个批次是一个工作单元**，一次只用一台 Thor，三张图也显示 1/1，并非漏跑两张。

## 05 · 下载并判断是否成功

1. 等详情显示 **已完成 1 / 1**，打开 **成果与契约**。未完成时显示「未生成」是正常的。
2. 在 `images · superres.zip` 旁点 **下载**，这是放大后的 JPEG 压缩包。`summary · result.json` 旁另点 **下载**，这是每张照片的尺寸、源文件名、摘要和本次质量参数。不要把「导出证据」当成图片下载。
3. 在 Finder 的「下载」中双击 ZIP，应只有一张 `01_chelsea_x3.jpg`。用「预览」打开，按 ⌘I 查看像素尺寸：应为 **450 × 300**，原始输入是 **150 × 100**。Safari 可能自动解压 ZIP，或为重名文件添加序号。
4. 再做一次 04，任务名改为 `我的超分测试-批量`，选 **`batch.zip`**、质量 **95**。可以改选「手动指定」，只选一台显示「满足」的节点，例如 `thor3`。无须重新发布、登记或启用。

| 批量输入 | 提交尺寸 | ZIP 内文件 | 应得尺寸 |
|---|---|---|---|
| camera.jpg | 170 × 170 | 01_camera_x3.jpg | 510 × 510 |
| chelsea.jpg | 150 × 100 | 02_chelsea_x3.jpg | 450 × 300 |
| coffee.jpg | 200 × 133 | 03_coffee_x3.jpg | 600 × 399 |

**自动核验，推荐做一次。** 下面这一段针对单张任务。终端提示后粘贴你自己的完整任务 ID，按回车。工具从平台重新下载两件成果，核对平台记录和本地输入的 SHA-256、ZIP 内文件数量、每张 JPEG、宽高和质量参数，自动保存到独立文件夹，避免多次下载重名。

```bash
printf '粘贴本次单张任务 ID 后按回车：'
read -r TASK
"$PY" 05_tools/results.py 03_inputs/single.zip --task "$TASK" && open "$HOME/Downloads/SR-results/$TASK"
```

批量任务将 `single.zip` 换为 `batch.zip` 并输入对应的新 ID。重复下载时若提示目录已存在，直接打开原目录，或在命令末尾给 `results.py` 增加 `--out "$HOME/Desktop/SR-check"`。`receipt.json` 是工具额外生成的下载凭据，不是第三个应用成果。

**不提交任务也能练习核验**：下面读取已下载的 Thor2 验收样本，显示三张尺寸及 `通过`。换成个人下载目录时，两件文件必须保持原名、未解压，且属于同一次任务。

```bash
"$PY" 05_tools/results.py 03_inputs/batch.zip --local 07_verified/task_868d0d58b8904306
```

![Thor2 超分对照](07_verified/compare.png)

左列是低分辨率输入按双三次插值放到同尺寸，中列是 Thor2 返回图，右列是清晰参考图。原图只用于制作样本和对照，未混入 `single.zip` 或 `batch.zip`。本例比较的是可执行性与真实结果，不承诺找回丢失的纹理、文字或人脸细节。

## 06 · 用你自己的照片再跑一遍

每次 **1–8 张**，请使用允许在实验室平台处理的非敏感照片。终端先执行：

```bash
mkdir -p "$HOME/Desktop/SR-photos"
open "$HOME/Desktop/SR-photos"
```

把 JPEG 或 PNG 拷进刚打开的文件夹第一层，不要放子文件夹。iPhone 的 HEIC 请先用 Mac「预览 → 文件 → 导出」转成 JPEG。第一次也可直接拿 `04_photos/blurred` 里的图练习。建议先放一张或两张。再执行：

```bash
MYZIP="$HOME/Desktop/my-sr-$(date +%Y%m%d-%H%M%S).zip"
"$PY" 05_tools/pack.py "$HOME/Desktop/SR-photos" "$MYZIP" && open -R "$MYZIP"
```

工具按文件名排序，自动编号、转 JPEG、放进 `images/`，不会修改原图。长边超过 768 像素的图会先等比例缩小；**3 倍以打包后的尺寸为准**，不是手机原始尺寸的 3 倍。它会重新编码 JPEG、去掉原文件名和元数据，不保留透明通道。记录终端显示的原名对应关系。HEIC 等不支持的文件不参与打包，请对照数量。

回到 04 的网页上传刚生成的 `my-sr-日期-时间.zip`，完成后在本终端核验：

```bash
printf '粘贴自备照片任务 ID 后按回车：'
read -r TASK
"$PY" 05_tools/results.py "$MYZIP" --task "$TASK"
```

想复现我用网页手动指定 Thor3 的测试，可直接上传 `03_inputs/repacked.zip`。它由 `04_photos/reference` 的三张较大 PNG 用相同工具生成，与模糊输入 `batch.zip` 不同；预期是 1536 × 1536、1353 × 900、1800 × 1200。

## 07 · 可选：在终端完成投送和下载

**这会新建真实任务**，与网页提交二选一。前提是 03 已启用个人应用。每执行一次会上传一个新数据集并新建任务，不覆盖登记。下面第一段自动选点；第二段只有你想另外指定 Thor3 并且该节点可调度时才用。

```bash
"$PY" -B 05_tools/submit.py 03_inputs/single.zip --quality 89
```

```bash
"$PY" -B 05_tools/submit.py 03_inputs/batch.zip --quality 95 --node thor3
```

工具打印网页详情地址，等待完成后自动下载并核验。个人照片可用 `"$PY" -B 05_tools/submit.py "$MYZIP" --quality 95`。轮询停止不会取消任务，勿连续重发。成功后用 05 的 `results.py` 可以补下载。命令行和网页使用同一套平台接口，代码在 `05_tools/submit.py`、`05_tools/results.py`。

## 08 · 可选：从源码重建，理解如何接入下一个算法

这次从零写的是**独立应用、推理流程、打包和平台对接**，不是从零训练权重。模型是 ONNX Model Zoo 的 `super-resolution-10.onnx`。程序解码 JPEG，将亮度归一化，按 224 × 224 推理，每块四周各留 16 像素上下文，取中间有效区域拼接；色度用双三次插值，最后合成全彩图。模型、许可证、来源与依赖摘要都在 `06_source.zip` 里。样图是 scikit-image 0.24.0 中三张 CC0 照片，经轻度模糊、下采样和 JPEG 编码制成。

**复现发行镜像。** 只有这一节需要连接开发服务器 `10.13.0.9:22031`。Mac 仍然不安装 Docker，也不解压业务源码成开发目录。先确认当前校园网或 VPN 能连开发服务器，SSH 使用已有授权；若提示主机身份未知，先核对指纹。

```bash
ssh -p 22031 root@10.13.0.9 'cd /root/projects/changan-orchestrator && /root/miniforge3/envs/changan-orchestrator/bin/python -V'
bash 05_tools/rebuild.sh
```

脚本用 `mktemp` 在服务器项目 `tmp/` 新建目录，传入 `06_source.zip` 与原版 OCI，解开源码，复用已校验的 Python 和依赖层，从 `main.py`、`photo_bundle.py` 和 ONNX 权重重做应用层及镜像清单，再生成登记 JSON。最后取回 `~/Downloads/sr-build.随机串/`，逐字节比较两个文件。它不重新训练模型、不需要在线下载基础镜像，也不会直接发布。看到 **镜像与登记文件逐字节一致** 即成功。本机已实际重建验证。查看完整展开的 SSH、SCP 与构建命令：

```bash
cat 05_tools/rebuild.sh
```

**可选：在服务器重做样图并直接调试算法。** 以下全部在 Mac 终端整段执行；不安装依赖，不改源码。此步骤是开发机调试，不是 Thor 实测。

```bash
D=$(ssh -p 22031 root@10.13.0.9 'mktemp -d /root/projects/changan-orchestrator/tmp/sr-lab.XXXXXXXX')
scp -P 22031 -r 06_source.zip 04_photos "root@10.13.0.9:$D/"
ssh -p 22031 root@10.13.0.9 "cd '$D' && bash -se" <<'REMOTE'
P=/root/miniforge3/envs/changan-orchestrator/bin/python
"$P" -m zipfile -e 06_source.zip .
"$P" 06_source/samples.py
mkdir -p work/input
cp 03_inputs/batch.zip work/input/input_data
printf '%s\n' '{"parameters":{"quality":95}}' > work/input.json
PYTHONPATH=06_source "$P" -B -c 'import main; main.run(main.Path("work"))'
"$P" -m zipfile -l work/output/superres.zip
cat work/output/manifest.json
REMOTE
```

**登记契约逐项对照**：打开 `02_register/photo-sr-x3.json` 查看完整实例。它不像 `06_source.zip` 内的构建模板，已经写入镜像真实摘要。

| 字段 | 本例的意义 | 换算法时怎么处理 |
|---|---|---|
| id / version / status | `my-photo-sr-x3` / `1.0.0` / `DRAFT` | 新应用用新 ID；改镜像时发新版本，登记确认后再启用 |
| image / architecture | `192.168.50.104:5500/changan/photo-sr-x3@sha256:…` / `arm64` | 必须取发布返回的 reference；不能用 tar 文件摘要或 `:latest` |
| command / args | `python3`、`-u`、`/opt/sr/main.py` 三项独立字符串；args 为空 | 填镜像内真实入口，不是 Mac 路径或 shell 脚本串 |
| input_schema | 必填 `input_data`，类型字符串，格式 `dataset` | 前端生成上传和数据集选择；本版仍是照片 ZIP 通道，非任意文件 |
| parameter_schema | `quality` 为整数，70–100，默认 95 | 自己的代码从 `input.json` 读取；不是界面有字段就自动生效 |
| resource_policy | CPU 2 核，GPU 0，内存 4096 MiB，工作区 16 GiB，成果合计 64 MiB | 是申请和限额，不是实测开销。根据模型和峰值需求调整 |
| output_schema | 必须交 `superres.zip` 与 `result.json` | 名称、角色、必选项和应用实际写入必须一致 |

**算法只需读写文件。** 平台先把原始 ZIP 放到容器 `/work/input/input_data`（无扩展名，用 ZipFile 打开），参数放在 `/work/input.json` 的 `parameters`。算法逐张推理，把 JPEG 打入 `/work/output/superres.zip`，把统计信息写到 `/work/output/result.json`。最后原子写入 `/work/output/manifest.json`，其中 `files` 列出每个成果的 `name`、`bytes`、`sha256`，不列清单自身。平台的辅助容器校验并上传，业务程序无需持有平台密钥或主动调用上传 API。

## 09 · 常见问题

| 现象 | 怎么处理 |
|---|---|
| 终端提示找不到文件 | 先重做 01，确认 `pwd` 末尾是 `SR-Kit`，不要在压缩包预览里执行。macOS 若限制终端读取桌面，按系统提示为需要的文件夹授权 |
| 8310 连接失败 | 仅在本机平台服务没启动时用下方启动命令。若平台已运行不需要重启 |
| 仓库连接不通或 TLS 报错 | 确认 Mac 地址仍是 `192.168.50.104`、仓库在 5500，使用 `certs/registry.crt`。不要更改证书校验或把地址改成 localhost |
| 下拉框找不到新应用 | 先看登记行是否“已启用”，关闭新建弹窗后重开，必要时 ⌘⇧R。选的是「通用任务」而不是「航拍建图」 |
| 单张被拒绝，提示至少 3 张 | 重新打开本文的任务中心链接，确认先选超分应用，强刷页面。旧建图入口仍要求至少 3 张；不要复制假照片凑数 |
| ZIP 不合法、成果未生成 | 不要用 Finder 随意压缩整个项目。先用随包 `single.zip`，再用 06 工具。此应用限 1–8 张且长边 ≤768；平台能登记较大的数据集不代表应用能处理 |
| 节点不满足、任务等待 | 查看候选表原因。确认至少一台 Thor 开机、在线、已入池且有空闲槽，改回自动选点。若镜像拉取失败，复查 02 的摘要和节点到仓库的网络 |
| 生成的图似乎不够清晰 | 这是轻量 3 倍亮度超分，不是运动去模糊、文字修复或生成式补全；质量参数不是锐度。用同尺寸比较 |
| 下载包和 JSON 对不上 | 用 05 的任务 ID 下载工具。它会拒绝错配的输入和已有同名目录，不必清空下载文件夹 |

仅在管理服务未启动时：

```bash
(cd "$ROOT/current" && CHANGAN_SKIP_REDIS=1 "$PY" scripts/manage.py start)
```

稍等几秒再执行 `"$PY" 05_tools/check.py`。上述命令不会安装、重配或重启 Zot、Redis 和 Thor。若仍失败，保留任务 ID、执行信息和事件，检查平台服务，不要重复提交。

## 10 · 实机样本和复核记录

以下是本次已有验收记录，不是你下一次提交的任务 ID。打开平台链接需要本机服务；`07_verified` 中的对照图、样本 ZIP、报告和下载凭据可以离线查看。

| 任务 | 操作 | 实际节点与结果 |
|---|---|---|
| [task_47a276b2c17a4238](http://127.0.0.1:8310/pool/console?page=detail&task=task_47a276b2c17a4238) | single.zip，质量 89，自动 | thor1，1 张 |
| [task_868d0d58b8904306](http://127.0.0.1:8310/pool/console?page=detail&task=task_868d0d58b8904306) | batch.zip，质量 95，自动 | thor2，3 张 |
| [task_39c20f3983874a6d](http://127.0.0.1:8310/pool/console?page=detail&task=task_39c20f3983874a6d) | repacked.zip，网页选已登记数据后手动投送 | thor3，3 张 |
| [task_152c408da75b487d](http://127.0.0.1:8310/pool/console?page=detail&task=task_152c408da75b487d) | 2 张合成噪声图，质量 100，命令行上传及投送，仅测大文件 | thor1，ZIP 14,572,698 字节；不作为画质样本，未随包附上 |

前三项均有本地结果，打开 `07_verified/任务ID/` 即可查看。四项使用平台的真实 K3s 节点，并非四节点并行或模拟数据回放。登记及初次上传通过管理 API 完成；第三次在网页真实点击创建，下载校验使用网页同一成果接口。
