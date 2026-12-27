"""boardwise.assembly3d — 跨板 3D 模型装配匹配与结构干涉检查（纯 Python 标准库）。

独立于立创真机 bridge 与绘制线：读取两块板的 OBJ / 3D ZIP（立创 get3DFile 导出格式），
按板间距 S 装配，用局部自适应网格 + 法线定向材料区间算法精确计算干涉深度、重合范围与净高缺口，
输出中文标注 3D 总览/特写 PNG、合并 OBJ/MTL、彩色 GLB 与单文件 WebGL 交互 HTML。
"""

__version__ = "0.1.0"
