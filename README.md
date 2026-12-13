# 车群任务编排调度与协同执行

2026年11月18日 **0.9.0 同图协同**：航拍建图支持单节点与多节点K3s阶段依赖编排，详情展示真实子模型状态、节点时间轴、计算重叠与融合成果。真实Thor2/Thor3分别完成18张标准、77张快速档；证明协同，不宣称获得加速。详见[协同建图交付与核验](docs/mapping-collaboration-20261118/交付说明.md)、[使用说明](docs/mapping-collaboration-20261118/使用说明.md)。

2026年11月18日完成 **0.8.0双模板**：视频分析与航拍建图同级选择，照片ZIP/建图参数、独立ODX ARM64 CPU镜像、真实Thor K3s批任务、正射预览和文件成果下载；通用任务只保留后续契约。真实两数据集重建、视频CUDA回归、取消清理与164项测试通过。详见[交付说明](docs/mapping-template-20261118/交付说明.md)、[使用说明](docs/mapping-template-20261118/使用说明.md)和开发计划第55节。
面向中期展示的可运行视频任务原型。管理服务接收视频、切分任务、读取资源快照并调度，独立执行器完成真实ONNX目标检测，回传事件并聚合结果。网页可查看工作流、调度依据、执行时间轴、识别结果、触发策略和历史对比。

2026年11月13日已接入第三张真实Thor：Thor1为K3s server兼执行节点，Thor2/3为agent，各有1个GPU。Thor3独立CUDA视频、两种三板调度、三板运行中取消及真实网页任务通过；三板各有独立容器、模型各加载一次、结束全部回收。详见[三Thor交付说明](docs/thor3-20261113/交付说明.md)与[部署使用说明](docs/thor3-20261113/部署与使用说明.md)。

2026年11月13日已接入第二张真实Thor：Thor1为K3s server兼执行节点，Thor2为agent，两板各有1个GPU。Thor2独立CUDA视频、两种双板调度、双板运行中取消及实际网页任务全部通过；每板每任务一个容器、模型加载一次、结束回收。详见[双Thor交付说明](docs/thor2-20261113/交付说明.md)与[部署使用说明](docs/thor2-20261113/部署与使用说明.md)。

2026年11月11—12日已切换Mac原生管理平台与首张真实Thor：Mac使用Miniforge专用环境`changan-platform`承载网页/API、网关、SQLite、Redis、FFmpeg及Zot仓库，Thor1原生K3s执行Linux ARM64视频容器。真实上传任务6片240帧全部CUDA、单容器模型加载1次并回收，网页创建及运行中取消验证通过；原服务器四lab已停用。部署、手动启动要求及后续四板计划见[交付说明](docs/mac-thor-20261111/交付说明.md)与[部署使用说明](docs/mac-thor-20261111/部署与使用说明.md)。以下日期条目保留历史演进。

0.2.0增加站内任务告警：超时或最终失败时提示，可查看未读数量、告警原因并标记已读或确认。详见[站内告警使用说明](docs/站内告警使用说明.md)和[本次交付说明](docs/站内告警交付说明_20261031.md)。

0.5.0 已改为 K3s 任务内会话复用（B模式）：每个参与节点启动一个容器并加载一次模型，连续处理多个视频分片，任务结束后回收。Docker构建镜像，K3s/containerd运行容器。当前为同一开发服务器上的 4 个 K3s 逻辑节点；真实 THOR 板卡尚未验证；服务器GPU环境验证见下方2026年11月8日说明。部署基线见 [K3s部署与使用说明](docs/K3s部署与使用说明.md)，当前执行方式见 [任务会话使用说明](docs/K3s任务会话使用说明_20261108.md)。

0.3.0增加候选筛选、下发请求与确认、失联影响记录和视频片段回放。详见[11月4日开发交付与使用说明](docs/周会开发交付说明_20261104.md)。

0.5.1 修复容器下载统计字段兼容和调度网络反馈：已有容器任务可显示下载耗时与速率，新调度可使用近期成功分片的下载观测。历史调度记录保持原样。见[修复与使用说明](docs/20261108_network_metrics/交付与使用说明.md)。

2026年11月8日按用户要求撤回0.6.0 GPU迭代，当前正式服务恢复0.5.1，保留B模式和传输统计。通用CPU/GPU容器的下一步方向及现有节点实测见[回退与调研说明](docs/rollback-gpu-20261108/回退与调研说明.md)。

2026年11月8日补齐原lab-1～4的通用CPU/GPU环境：原节点身份和数据卷保留，使用统一节点镜像、NVIDIA运行时与统一CPU/CUDA业务镜像；四个lab可共享同一物理GPU。普通Pod已经验证同进程CPU→CUDA→CPU实际模型执行。业务程序保持0.5.1，现有视频任务仍显式使用CPU；GPU设备声明及模型选择的业务接入尚未修改。详见[通用环境部署与使用说明](docs/unified-nodes-20261108/部署与使用说明.md)。

2026年11月10日新增0.5.2：正式视频模型在原通用会话容器内尝试CUDA，记录实际执行证据及CPU回退原因；补齐启动、模型加载/预热、分片与逐帧前向计时，网页提供时间轴及CPU/GPU分段对比。B模式保持。CUDA初始化超过原1 GiB主机内存限制的实测问题已通过统一2 GiB预算修复。性能实测分别报告稳定前向和端到端，当前短视频尚未获得端到端加速。见[交付说明](docs/gpu-timing-20261110/交付说明.md)与[使用说明](docs/gpu-timing-20261110/使用说明.md)。

2026年11月11日已SSH核查首张真实Jetson AGX Thor：L4T 39.2.1、CUDA 13.2.2、TensorRT 10.16.2，CUDA设备内存与TensorRT合成小网络GPU执行通过。Docker已装、K3s未装；YOLOX与平台视频任务尚未验证。双向网络、ARM64制品及应用多架构支持为下一步重点。见[环境评估与后续计划](docs/thor-baseline-20261111/环境评估与后续开发计划.md)及[检查复现说明](docs/thor-baseline-20261111/检查复现与资料说明.md)。

## 快速进入

2026年11月15日本机运行根目录已迁至 `/Users/eins/code/changanPlatform`，当前程序入口为 `current/`。详见[目录迁移与使用说明](docs/native-root-migration-20261115/迁移与使用说明.md)。

当前正式管理服务原生运行于Mac，入口为 <http://127.0.0.1:8310/?release=20261113-thor3>，API文档 <http://127.0.0.1:8310/docs>。Mac重启后在登录用户会话启动：

```bash
source /opt/homebrew/Caskroom/miniforge/base/etc/profile.d/conda.sh
conda activate changan-platform
python "/Users/eins/code/changanPlatform/current/scripts/install_native_services.py" \
  --root "/Users/eins/code/changanPlatform" \
  --env-prefix "/opt/homebrew/Caskroom/miniforge/base/envs/changan-platform" \
  --gateway-host 192.168.50.231
```

不再通过启动服务器四lab或SSH端口转发进入当前平台。源码工作区仍为服务器`/root/projects/changan-orchestrator`，SSH使用`ssh -p 22031 root@10.13.0.9`；源码修改、测试及镜像构建继续在该处的`changan-orchestrator`环境进行。

## 文档

- [开发计划与实施记录](docs/开发计划.md)
- [节点平台代码评估与集成计划](docs/resource-pool-review-20261115/评估与集成计划.md)（2026年11月15日；评估完成，尚未实施集成）
- [交付物说明](docs/交付物说明.md)
- [使用说明](docs/使用说明.md)
- [接口与联调说明](docs/接口与联调说明.md)
- [测试与验证](docs/测试与验证.md)
- [演示脚本](docs/演示脚本.md)
- [第三方组件与素材](docs/第三方组件与素材.md)

## 代码与验证

| 目录 | 内容 |
|---|---|
| app/ | API、持久化、编排调度、资源池适配、连接器与视频切分 |
| workers/ | 容器任务入口、ONNX推理；旧HTTP执行器仅用于兼容回归 |
| web/ | React界面、构建及浏览器测试 |
| scripts/ | 启停、资产准备、环境复现、集成测试和基线测试 |
| tests/ | 状态机、接口、幂等、调度与契约测试 |
| configs/ | systemd及环境配置示例 |
| docs/ | 开发计划、交付文档、原始测试记录和截图 |

```bash
python -m pytest -q
python scripts/integration_sessions.py # 默认连接隔离验证实例8410
# 旧 scripts/integration.py / benchmark.py 仅用于 process 后端
cd web && npm run build && npx playwright test -c playwright.k3s.config.js
```

集成测试会真实创建任务和重启本项目进程，运行前应确保无其他在途工作。请勿将一次成功演示或服务器基线结果写为真实车端验收通过。

本仓库后续代码开发均在服务器完成；进展记录在开发计划，不再维护接手文档作为开发日志。

## 代码仓库与协作

GitHub 仓库：<https://github.com/EinsZack/changan>。服务器上的本目录是开发工作区，`main` 分支保存已验证版本。

开始工作前检查 `git status` 并执行 `git pull --ff-only`；按功能提交源码、必要测试及使用文档，验证后推送。提交说明和具体流程见 [CONTRIBUTING.md](CONTRIBUTING.md)。

模型与视频按 `assets/manifest.json` 和校验值准备；运行数据库、上传文件、凭据、依赖目录和构建产物不入库。仓库中的旧测试报告保留各自生成日期，不代表当前版本已复测。

## 任务详情统计展示

2026年10月31日补充“任务详情 → 传输与吞吐”：展示已有片段输入量、下载耗时与速率、处理吞吐，以及调度时保存的网络观测。详见[使用与验证说明](docs/任务传输统计使用说明_20261031.md)。


本轮新增已审核通用应用登记、Schema驱动任务表单、通用K3s batch Job执行和成果清单校验闭环。详见[通用应用登记与任务使用手册](docs/通用应用登记与任务使用手册.md)。
