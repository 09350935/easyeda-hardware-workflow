# 嘉立创 EDA 硬件工作流

一套用于嘉立创 EDA 专业版的硬件设计方法和 Agent Skills，涵盖器件选型、原理图绘制与审查、PCB 布局和硬件调试配图。各 Skill 可以单独使用，也可以按设计阶段接起来用。

| 阶段 | 技能 | 交付依据 |
| --- | --- | --- |
| 选型 | [嘉立创器件选型](.agents/skills/easyeda-part-selection/SKILL.md) | 电气规格和最坏条件、完整 MPN、料号、封装和引脚核验 |
| 原理图 | [原理图绘制与审查](.agents/skills/easyeda-schematic/SKILL.md) | 可读图纸、实际引脚网络、保存前和真实重载后的完整 DRC |
| PCB | [PCB 同步和布局](.agents/skills/easyeda-pcb-layout/SKILL.md) | 同步核对、逐器件账本、整板及局部图、布局确认 |
| 调试 | [硬件调试配图](.agents/skills/hardware-debug-visuals/SKILL.md) | 同版原理图和 PCB、可追溯的接点编号、标注和复核结果 |

## 使用方式

打开本仓库，从对应目录的 `SKILL.md` 开始。要在自己的项目中复用时，把对应 Skill 的整个目录放入该项目的技能目录，或交给 Agent 阅读。保留 `references/`、`scripts/` 和 `agents/` 等实际存在的配套目录。运行前确认目标工程、板版、任务范围及编辑器未保存状态。

新设计从选型和原理图开始。全工程原理图在热态和真正重开工程后都通过严格 DRC，再同步 PCB。布局要逐器件、逐模块和整板核验，取得具体版本的布局确认后，才开展布线。调试配图按用户当前请求启用，可从已制造的同版工程取证。

嘉立创操作用当前安装版本的原生编辑器、CLI 或 API。调试标注脚本使用 Python 3.11+ 与 Pillow，KiCad 焊盘几何导出使用 KiCad 10 自带的 Python。对于嘉立创 PCB，可把已核实的原生几何转成配图 Skill 的输入格式。原理图和实物照片也支持经核对的像素标注。 [嘉立创官方 CLI 文档](https://prodocs.lceda.cn/en/api/guide/cli.html)

本仓库为独立维护的工作流。许可证适用于仓库中的自有文档和脚本。嘉立创 EDA、KiCad 及外部资料按各自的许可使用。 [MIT License](LICENSE)
