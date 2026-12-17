# 几何与裁图元数据说明

`left-geometry.json` 的 pins/segments/flags/groups 均来自实际 `vcc-candidate.layout.json`，不变。

初版 `left-geometry.json` 将裁图字段写成 `crop_on_4x_canvas=[200,100,1500,900]` 且 `crop_size=[1300,800]`。`QImage.copy(x,y,width,height)` 的参数是位置和宽高，因此实际 `left-detail.png` 为 **1500×900**，不是 1300×800。`detail.py` 已修正为 `crop_rect_on_4x_canvas` 与 `crop_size=[1500,900]`，此说明优先于初版 JSON 的裁图字段。
