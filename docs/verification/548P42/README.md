# 548P42 — 六件原生符号素材，同位姿数据提取

2026-11-14。main HEAD由根冻结 `f23b801aff30772c888f4e0ed129e73c4d741e35`，混合未提交。仅数据提取，不是原理图交付；未改生产合同或渲染器。P40并行编译器源码未读取/import。

## 产物与来源

`J2.native.svg`、`C8.native.svg`、`C9.native.svg`、`R4.native.svg`、`R5.native.svg`、`R6.native.svg` 为六份自包含原生art；`manifest.json`显式记录 logicalPart/symbolRef、源器件UUID、origin、state pose、逐脚内外端、原始pins、CSS、文件hash与来源hash。`six-groups.original-positions.svg`只是六组重组证明，**不含导线、旗、位号/值，不能当原理图**。

来源为P44原生SVG SHA `2be91a97bbb022ecaa97abf6831fc90ef3109a2db91d3905f4a77018bb2f6dbd`、同页geometry SHA `dcc15a9068fd00e402416cde4b439f78c9cf141588111b3c37ec1fb635dd78a5`及六份原始pins；P26电路只用于逻辑位号与symbolRef映射，P37只用于比较当前pose。所有来源前后SHA全等，原文件完整保留。

每组只以原origin做 `translate(-origin.x,+origin.y)`，局部坐标保持SVG的x右/y下，保留原state旋转/镜像；未把它变成canonical pose。源root的48字符linejoin/linecap CSS和root fill原样保留。全部图元inline style；引用检查无url()/href，**无需defs或外部图像**。Arial字体声明保持原样，字体字形未嵌入；未证明跨平台字形一致。

去掉12个直接part_attr人工位号/值节点，保留16个嵌套于ESP引脚的原生脚名/号文字。原生轮廓、极板、pin-bar及内嵌脚文字树与源逐节点相同，未将P44人工ATTR写入profile。独立器件外的25wire/5netflag/sheet/table未提取。

## 实测与反证

脚本均stdlib，外包单进程timeout60s；无boardwise import/pytest/compile/真机。

```text
<local>/Python314/python.exe -X utf8 .tmp_548p42_native_art/extract.py
extracted=6 pins=18 human_attrs_removed=12 deps=0 hashes_unchanged=True
P37 same-pose=J2,R4,R5,R6
P37 POSE_MISMATCH=C8,C9

<local>/Python314/python.exe -X utf8 .tmp_548p42_native_art/verify.py
roundtrip native art trees=6/6; tip+inner-end=18/18; max_error=0
direct human attrs=0; removed=12; nested pin texts=16; wires/flags/sheet=0; deps=0
tip+5 RED; inner-end+5 RED; each other-endpoint check stays 18/18 GREEN; pin count stays18
pose mismatch explicitly retained: C8,C9; all source hashes unchanged=True
```

三条最终命令均exit0；复验脚本从新SVG读取嵌套translate求和，从raw Rotation/PinLength独立算两端，不import提取脚本。tip+5和inner-end+5各在内存触发几何断言红，另一端18/18及脚数18仍绿。完整读数在 `verification.json`，日志在本批tmp。首次元数据侦读误把LayoutPlan的partId写为id，KeyError后按实际键读取；未改任何输入或产物。

## 电容镜像的静态实证（根追加要求）

P44两电容都是state `rotation270,mirror=true`，P37是`270,false`，manifest仍如实标pose不同。按已实测的先转后镜像合同，两pose的已旋转图形差别是origin的垂直轴反射，即局部SVG x取负。

`cap_symmetry.py`将每个电容的全部polyline及pin-bar展开成带原style/class的**无向线段多重集**，不是仅比较bbox。各6条线（两极板、两内部引线、两pin-bar）对x反射逐项相等；两组各自text/tspan均0，无需反射字体。故这**两份具体art**在这两个pose的可视几何等价，未推广到任意电容或任意pose。

```text
<local>/Python314/python.exe -X utf8 .tmp_548p42_native_art/cap_symmetry.py
C8: 6/6 styled undirected segments invariant under x reflection; text=0
C9: 6/6 styled undirected segments invariant under x reflection; text=0
each plate endpoint+1 negative rejects symmetry; each two pin-bars and text=0 stay GREEN
```

exit0，逐线段及负控见 `cap-mirror-equivalence.json`。仅移动一条极板的一端x+1，反射多重集不再相等；两个pin-bar、text=0仍绿。该证明不改变生产pose接纳策略，也不把pose字段改成相同。

## 后续边界

若下批扩展原 `svgpreview.render_svg`，可显式传入本批带来源/pose的art sidecar，由原函数可选消费；原默认bbox预览应明确几何诊断身份。现有生产接口尚不支持此输入。J2/R4/R5/R6同pose直接平移有素材依据；C8/C9跨mirror有本批限定的逐线证明，仍应由接入批明确消费。其他旋转/镜像、更多符号、动态脚文字、原生旗/ATTR外观均未验；没有新生产renderer、没有整图视觉签字。最终外观仍由既有export.render验证。

本批6次functions.exec、1次协调消息，0子代理；仅允许的tmp/evidence落盘，无git写、删除移动、源码/测试/PROGRESS改动、真机/daemon或后台进程。未接近20步/15分钟预算；根独立复验并统一记录PROGRESS。
