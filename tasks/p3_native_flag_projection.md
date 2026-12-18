# P3-G1 · 单脚旗图元投影（shared 单独集成锁）

范围：只改 `core/symbolprofile.py` 中 `flag_glyph_box` 的显式旗用途及新增 `tests/test_p3_native_flag_projection.py`，不改调用签名、profile 版本、原始测量、哈希、解析、网类、布局、闸门、CLI/DSH 或写回。D0 离线反例：0° 单脚地的脚尖在 (0,0)，图元在 y=−19..−10，旗盒却在 +10..+19；180° 反向同错。M14/M30 的首候选各因同一引线报两条硬错，M08 独立投影还揭示异网擦边。先证投影，后续占位和预算各自独立派单。

## 既有接口的两种输入

- 本函数只供已被调用方确定为旗的对象测量，不以名称、来源字符串、单脚数擅自把普通件转旗。**仅在该调用语境**，恰一脚且有本体的 profile 以原生 SYMBOL 坐标表达；锚点是变换后的唯一脚尖。先将本体与实际引脚线的包络相对脚尖表示（计入接入点；能够量得脚长与方向时计入朝内端，不以未知数据臆造长度），再以 `pose_box` 按给定角度刚体投影，不额外套族偏角。图元的方向和不对称轮廓不可用绝对值或只翻 y 代替。接入点是占位边界而非对任意线的豁免。
- 无脚约定库保持原有族偏角、量法与 P48 非法输入拒绝，未测本体仍为 None。多脚不套用单脚公式；普通零件的 `pose_box`、脚尖、读库行为不动。不得删除脚、篡改 profile 的本体、消除来源或改 geometry hash 来让候选通过。
- 消费链：`drawcompiler._flag_box/_flag_seats/_place_flag`、`readability._flag_glyph_box/_drawn_extents` 必测，`islandlayout._flag_seat`、`pagecompiler._glyph_box`、`svgpreview.render_svg`、`drawapply` 障碍共享同一投影。地旗无额外原生字行，电源旗名字在远端，不能把字行算进几何投影函数。

## 兼容矩阵和反例

|范围|必须成立|反向检验|
|---|---|---|
|合成原生单脚地/电源，0/90/180/270，非零脚尖|包络由独立顶点计算，与预约、闸门及页面一致|还原旧二次翻转，合法接入/实穿判定翻红；省去相对脚尖平移或杆端，偏心/穿杆翻红|
|无脚约定书与缺失体|旧盒与 None 不变，以上变异下仍绿|P48 负 y 无脚地仍拒；负 y 有脚普通件仍可读，不按名转旗|
|离线 V4 `.epro2` 单板/多板选定一板|M14/M30 独立选板、真地类与原始 alias 不变；M08/M23 为扩展|不跨板借数据；不触及重复 PCB 拒绝及分歧库不得串板；这两类非本批新增覆盖|
|V3 宿主、其它容器、在线、CBB、持久写回|未覆盖|本次不承诺这些路径的兼容或交付|

先做 `quick tests/test_p3_native_flag_projection.py` 的旧码红例，再修复；邻域包括 `test_p48_ground_profile_contract.py`、`test_143f_symbolprofile.py`、`test_143c_readability.py`、`test_534w_flag_body.py`、`test_068d_native_flags.py`、`test_068j_preview.py`、owner/layer。主审相对工作树预像 diff、隔离双变异 cp + SHA-256、合成图和逐题证据；最终点名 L2。回退只允许经确认以 `.tmp_p3_g1_ca5cf37/hashes.json` 核准的预像逆转本批片段，不能用 HEAD 覆盖混树。没有 git 写、移动删除、网络、真机、全量授权。
