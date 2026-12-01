# H639B-2 / TrackSegment 的直线来源标记

> 状态：shared 半条主代理验收通过，待提交；消费半条另行实施。

证据：EasyEDA LINE/ARC 格式没有 `straight` 键；真正缺口是 `parsers/kicad.py` 把 `arc`
摊平成与 `segment` 完全同型的 TrackSegment，后续无法区分精确直线与近似弦。

文件域：`core/geometry.py`、`parsers/kicad.py`、新 `test_h639b2_track_straight.py` 与本文件。
不得改既有 fixtures、EasyEDA ARC 角度语义、netpath/measure（下批消费）；不真机、不 git。

验收：字段在 dataclass 最末且默认 True，旧位置参数不变；KiCad segment=True、arc 每段=False；
普通构造与 ARC 身份两项变异先红；kicad/geometry 聚焦全绿。
