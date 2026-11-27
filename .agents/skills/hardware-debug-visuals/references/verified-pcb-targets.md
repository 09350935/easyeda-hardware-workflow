# 焊盘落点校验

这个模式从指定版次的 PCB 几何读取位号、焊盘号、网络和位置。它检查箭尖是否落在该面的可见铜区，避开钻孔与相邻焊盘。现场核对实板、装配遮挡、量测可达性，以及原理图与 PCB 的电气对应，仍按 Skill 的取证步骤完成。几何文件和底图来源确认后再建立校准，文件哈希用于防止后续拿错文件。

## 原生几何

- 标注端使用 Python 3.11 或更高版本及 Pillow。
- KiCad 10 用其自带的 Python 运行下面的导出脚本。分别指定 `top` 或 `bottom`，再用同一个板文件导出相应面的 PCB 原生底图。底图应能辨认铜箔或阻焊开窗、丝印和板框。导出和标注只读取工程。
- 嘉立创 EDA 用当前版本的原生接口核对文档、板面、焊盘图元 ID、脚号、网络和绝对几何。只有能从原生输出取得下面的铜形、开窗、钻孔和同版快照时，才使用校验模式。只有焊盘中心或测试点报表时，继续保留人工确认，避免把中心点当成可测铜面。

```powershell
& '<KiCad 10 自带的 python.exe>' scripts/export_kicad_pads.py <board.kicad_pcb> pads.json --side top
python scripts/annotate.py pcb.png marks.json pcb-annotated.png --board <board.kicad_pcb> --geometry pads.json
```

几何 JSON 包含 `version: 1`、完整 `board_sha256`、`side` 和 `pads`。每个焊盘含 `id`、`ref`、`pad`、`net`、`center_mm`、`copper`、`opening` 和 `drill`。后三个字段均为多边形区域列表，每项含 `outline` 和可选的 `holes`。点采用板正视坐标的毫米值，X 向右、Y 向下。导出本面的全部器件焊盘，脚本据此排除相邻焊盘。缺少开窗的目标没有可用落点。

## 校准底图和输入目标

在**未经裁切的原图**上找至少四个来自同版图纸的地标。前三个要分布开且不共线，后续地标专门做检查。优先选容易辨认的定位孔或同版器件标记，避免用待标焊盘充当地标。镜像状态按实际图像定义，不能只从正反面推断。图像若重导出、缩放、翻面或预裁切，重新确认哈希与地标。图生成功能对正投影底图使用仿射映射，透视实拍仍用人工复核的像素模式。

下面的哈希和坐标是输入格式示例。`crop` 和 `tail` 仍按原图像素给出。`target.pad` 用字符串。同一位号同一脚号有多个物理焊盘时，另给原生图元 `target.id`。可以省略 `tip` 由脚本选落点，或传整数像素 `tip` 让脚本核验指定位置。

```json
{
  "view": {"side": "top", "mirrored": false},
  "capture": {
    "board_sha256": "<原生工程快照完整 SHA-256>",
    "image_sha256": "<底图文件完整 SHA-256>",
    "view": {"side": "top", "mirrored": false},
    "anchors": [
      {"board_mm": [10, 10], "image_px": [100, 100]},
      {"board_mm": [70, 10], "image_px": [700, 100]},
      {"board_mm": [10, 50], "image_px": [100, 500]},
      {"board_mm": [70, 50], "image_px": [700, 500]}
    ]
  },
  "marks": [
    {"target": {"ref": "TP1", "pad": "1", "net": "OUT"},
     "number": "1", "note": "红笔", "tail": [205, 240], "color": "#B32933"}
  ]
}
```

底图、板文件、板面、镜像、独立地标或预期网络有冲突时，脚本停止出图。遇到焊盘太小、目标重叠或图像拥挤，先放大取局部再试，交付前打开图复核标签、方向及图注。几何文件、校准 JSON 和整板图都可能包含未公开板级设计数据。
