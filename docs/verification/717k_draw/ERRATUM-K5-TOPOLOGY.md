# 717K-K5 拓扑语义勘误

## 原始网表事实

`inputs/out.circuit.json` 明确声明：

- R1 在 VIN 与 OUT 之间：R1.1=VIN，R1.2=OUT；
- C2 在 VIN 与 GND 之间：C2.1=VIN，C2.2=GND；
- R2 与 C1 都在 OUT 与 GND 之间：R2.1/C1.1=OUT，R2.2/C1.2=GND。

因此正确读法是：**R1 是 VIN→OUT 的串联件，C2 是 VIN→GND 的输入旁路；R2 与 C1 是 OUT→GND 的并联泄放/延时支路。**

## 需要纠正的旧表述

717J 预注册和 717K 计划沿用了“R1/C2 是 VIN→OUT 并联两端支路”的描述。该描述与上述源网表不一致，不得继续用于功能盲读或后续派单。R1 与 C2 共享 VIN，但 C2 的另一端是 GND 而不是 OUT，所以二者并不构成 VIN→OUT 并联。

本勘误不改变 CircuitSpec，也不改变既有候选的电气判定；它纠正 agent 的功能解释。后续视觉验收与文档必须按源网表描述，不得为了迎合旧文案把 C2 改接到 OUT，也不得借“编译通过”掩盖语义错误。

## 独立视觉需另行核对的事项

五张诊断预览中，J1.2 与远处 HOST_OUT 文字之间没有可见导线。K2 已证明普通 HOST_OUT 没有 LayoutSegment，只有交付侧 stub 合同；K5 诊断图因此不能宣称 HOST_OUT 的可见连接通过。最终视觉结论以独立盲读报告为准，机器 compile/readability 不抵消该图面问题。
