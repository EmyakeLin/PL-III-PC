# 用 Operate 执行原生操作

`Operate` 的一节调用一个公开的原生动作。组合动作可以执行多条原生指令，群体动作按目标结算。读信息用 `Get`，需要拿到上一个动作的实际执行结果时紧接 `Log`。起始触发时机写在词条上。

## 从一句效果开始

**目标获得 3 点普通护盾，再受到 5 点普通伤害。自己按目标实际损失的生命获得能源。**

`Operate Shield normal, 3 -> @T | Operate Damage 5 -> @T | Log | Apply Effect.Energy + Val -> @S`

在没有其他修正时，普通护盾抵挡 3 点，`Log` 把 2 放进 `Val`。把第二节改成 `Operate Damage 5, concept -> @T`，在同样的局面中得到 5。两种写法都让游戏处理护盾、伤害修正和实际扣血。

**下一颗骰子存在，且能足额支付 3 能源时，给它加两级。**

`Operate NextDieOnCard -> @C | Log -> Inst-Next | Check Inst-Next != None | True: | Spend:Full @S Effect.Energy 3 | Log -> Val-Paid | Operate DieLevelAdd 2 -> Inst-Next If Val-Paid == 3 | Check-End`

先检查骰子，再花能源。没有下一颗骰子时不会付款。`Inst-Next` 保留了第一步的结果，之后的回执可以单独保存。

**抽一张牌。只要确实抽到了，就发布命名事件。**

`Operate Draw 1 -> @S-P | Log | Operate Publish "TurnPulse" If Val > 0`

`TurnPulse` 是自定义事件名。也可写 `Publish TurnPulse If Val > 0`。监听者可以先运行 `On TurnPulse: | Operate Draw 1` 等待一次事件，或以原生词条的 `trigger_type` 为 `event`、`trigger` 为 `TurnPulse` 登记。发布不附带额外的字典参数。

## 读懂签名

- 原生英文名按与 `Status.` 相同的拼写规则生成。例如 `DIE_LEVEL_ADD` 变成 `DieLevelAdd`，`SET_HP` 变成 `SetHP`。大小写敏感。
- 箭头右边放接收对象，从操作数里取出该对象后，其他输入仍按原生顺序排列，用逗号分开。省略末尾带默认值的参数时，使用签名中的默认值。
- 只有单一接收类型且有对应默认对象时可以省略箭头。角色、玩家、技能卡、骰子分别默认取 `@S`、`@S-P`、`@C`、`@D`。多个可能类型要写明，例如 `Operate TurnCostAdd 1 -> @S-P` 改玩家公用费用，`Operate TurnCostAdd 1 -> @S` 改角色独立费用。
- 无接收对象时不写箭头，例如 `Operate RandomInt 1, 6 | Log -> Val-Roll`。可以传已经读取的变量、数值表达式、`True`、`False`、签名允许的 `None`、实例和列表。枚举用签名列出的值，任意文本放入英文双引号。效果必须按 `Effect.` 加原生 ID 书写。
- `Operate Status Effect.Burn, 3 -> @T` 与 `Apply Effect.Burn +3 -> @T` 走同一条原生操作。`Transfer` 和 `Spend` 也保留。`Get` 用于无副作用的查询，`Operate` 按对应的原生操作语义执行，可能触发其他词条。

| 想做什么 | 可以写成 |
| --- | --- |
| 修改当前骰的最终点数 | `Operate DieFinalAdd 2 -> @D` |
| 修改当前技能卡的最终点数 | `Operate SkillFinalAdd 2 -> @C` |
| 下回合给己方每个角色增加一次交锋 | `Operate NextTurnDuels 1 -> @S-A` |
| 直接保存骰子上的自定义记录 | `Set Status.Bool-Ready = True -> @D` |
| 施加状态并保存实际增加量 | `Operate Status Effect.Burn, 2 -> @T \| Log -> Val-Added` |
| 只在本次伤害结算前增加伤害 | `Operate AddDamageModifier modifiers, damage_add, 2 -> @T`，触发时机选 `BEFORE DAMAGE` |

## 回执与限制

单个动作返回数值、布尔、实例或列表时，`Log` 分别更新 `Val`、`Bool`、`Inst` 或 `List`。显式写 `Log -> Val-Added` 只更新命名变量。多个原生栈输出按顺序合为列表，例如 `Operate Divmod 7, 3 | Log List | Operate First List | Log Val` 得到商 2。动作被取消时，回执可能为空。动态结果可能为空时请明确指定变量。

不返回结果的动作、群体动作和带末尾 `If` 的动作后不能直接读取回执。需要逐个取结果时可在 `Loop` 里操作单个实例。需要有条件地处理回执时，将动作和 `Log` 一起放进 `Check` 分支。

接收对象和参数由底层在编译时检查，动态值在运行时复核。群体会在第一个动作前检查所有成员。实际执行仍逐个经过原生处理，后续成员可能因前一个动作触发的效果而失效。整个群体没有事务回滚。

看不到的牌、其他对局的对象、当前卡包无权使用的效果和不属于当前结算的临时引用，不能通过 `Operate` 绕过限制。卡牌、骰子和角色的自定义记录沿用带类型的变量名与卡包隔离。不能直接写引擎标志。

需要玩家决定时可用 `Choose` 或 `Get @C Target:Select`。等待和恢复由引擎处理。中间结算、需要程序块或字典的栈词、直接操作栈帧的指令仍保留在原生路径中。

## 编辑器怎样取得写法

`Native(game, pack=pack).scope` 和编译器使用同一套原生声明。`scope.complete("Operate ")` 列出名称。`scope.complete("Operate Damage 1, pi")` 返回 `pierce`。`scope.usage("Damage")` 提供单行示例 `source` 和需要预先赋值的变量及其类型 `variables`。示例文本与变量需按当前词条替换。详细的输入、接收类型和返回类型可从 `models.actions.actions()` 取得。

修改操作时，在 `models/opcodes.py` 的原生 `OPERANDS`、内建命令函数签名或 `entry/stack_words.py` 的登记处声明一次。`Signature` 保留原生栈的字段顺序，`on` 标识接收对象，`Internal` 声明需要内部执行环境的原因。新操作无需在 PLScript 解析器登记名称。运行 `python -B -m unittest tests.test_pls_operations` 验证发现、编译、回执及实际调用。
