# 用 PLScript 写一个角色

[primer.json](primer.json) 含一个普通角色和三张技能卡。人物数值、费用、骰面和触发时机沿用原生卡包格式。每个词条的操作都用单行 PLScript 写成。示例单独存放，默认选角名单不变。

在 V1.0.0 目录运行 `python -B -m unittest tests.test_pls_interfaces.PlainPack` 可以用真实管线复现这个角色的第一回合。常规加载器也支持 `load_characters_from_packs(extra_packs=[Path("examples/pls/primer.json")])`。传入 `Game.deploy_rosters` 时，编译器先校验双方脚本，再登记原生词条。原生程序与 PLScript 可以放在同一张卡的不同词条里。

## 先决定从谁身上读

角色被动在 `on_turn_start` 触发。自己控制至少三张手牌时获得一层能源。

`Get @S Status.HandCount | Apply Effect.Energy +1 -> @S If Val >= 3`

把 `@S` 换成 `@S-P`，条件就按玩家整手牌计算。两名角色分别控制两张、五张时，三次查询依次得到 2、5 和 7。同侧转手后总数不变，角色各自的结果会变。

| 想知道什么 | 写法 | 读到什么 |
| --- | --- | --- |
| 当前是第几回合 | `Get @G Status.TurnNumber` | 第一回合为 1 |
| 已经结束多少个回合 | `Get @G Status.TurnCount` | 第一回合开始时为 0 |
| 角色还可交锋多少次 | `Get @S Status.RemainingDuels` | 当前剩余额度 |
| 玩家公用费用 | `Get @S-P Status.AvailableCost` | 当前可用公用费用 |
| 角色独立费用 | `Get @S Status.AvailableCost` | 当前可用独立费用 |
| 当前卡牌花费 | `Get @C Status.Cost` | 卡上的费用值 |
| 当前骰的点数 | `Get @D Status.Value` | 变动点数 |
| 当前骰的最终点数 | `Get @D Status.FinalScore` | 尚未结算时可为空 |
| 还可使用的骰面 | `Get @C Status.PlannedFaces` | 只读骰面列表，考虑重复和使用条件 |
| 己方本回合拼点胜利次数 | `Get @S-P Status.ClashCount "win"` | 按所属玩家汇总 |
| 对面所有存活角色的烧伤 | `Get @T-A Effect.Burn` | 求和，共享效果池只算一次 |
| 当前事件的手牌变化前张数 | `Get @G Status.Event | Get Inst Status.PreviousCount -> Val-Old` | 用在 `on_hand_changed` |

`@O` 始终指当前词条挂在哪个对象上。`@C`、`@D` 和 `@T` 依赖触发时机。单方面使用技能时有可能还没确定目标。示例中的 Spark 先在 `on_skill_use` 记录是否拥有能源。

`Get @S Effect.Energy | Set Status.Bool-Charged = Val >= 1 -> @O`

随后在骰子的 `on_dice_hit` 中取同一张卡的记录，确定目标后施加效果，并按骰子点数结算伤害。

`Get @C Status.Bool-Charged | Apply Effect.Burn +2 -> @T If Bool | Get @O Status.Value | Operate Damage Val -> @T`

这条操作带有原生 `damage_part` 标记。在原生引擎里这关系到该段是否作为伤害部分结算。

## 读取、计算和记录

裸结果按类型进入 `Val`、`Bool`、`Inst` 或 `List`。显式保存到带名字的变量会保留原来的裸值。数值和布尔不能混存。原生枚举与文本标识可放在 `Inst` 中比较。列表冻结集合成员和次序，列表里的角色、牌等仍指向真实实例。

`Get @S [Status.MaxHP - Status.HP] | Min 2 | Operate Heal Val -> @S`

`Get @S-P Status.Hand | Set Val1 = 0 | Loop [List] -> Inst-Card | Get Inst-Card Status.Cost | Val1 + Val -> Val1 | Loop-End`

`Get @S Status.TurnState -> Inst-Turn | Get Inst-Turn Status.Val-Used ?? 0 | Val + 1 | Set Status.Val-Used = Val -> Inst-Turn`

`Set Status.` 只允许保存带类型的自定义记录。角色记录跟随角色，`TurnState` 记录下一回合重置，卡牌与骰子记录跟随原生使用状态。未设置的记录为空。实际层数为零时 `Get @S Effect.Burn` 得到 0。拼错成员、找不到效果或无权读取会报错，`??` 只处理空值。

`Apply Effect.Burn +3 -> @T | Log -> Val-Added`

单次动作的 `Log` 只能紧跟该动作。`Apply` 返回实际增量，`Spend:Full` 未足额支付时得到空值。`Operate Draw 1` 返回实际抽到的张数，`Operate Damage 2 -> @T` 返回实际生命损失。

## 如何让角色执行动作

见 [Operate 写法与回执](OPERATE.md)。输入 `Operate ` 后可从原生操作签名取得名称、参数顺序和类型。例如 `Operate NextDieOnCard -> @C | Log -> Inst-Next | Operate DieLevelAdd 2 -> Inst-Next If Inst-Next != None` 先取得当前卡的下一颗骰子，再给它加两级。

## 如何发现可读信息

- `models.observations.members(type)` 提供原生静态成员、输入、结果和可见性。英文成员名从声明直接生成，区分大小写。新增加的持久数据在原生对象上标注类型，纯计算用 `@fact`。集合会派生数量查询。生成的同名拼写冲突会报错。
- `View.discover(instance)` 和 `View.read(instance, key, *inputs)` 按观察者限制读取。事件成员来自当前上下文。牌区内容仅所属玩家能读取。接口不会遍历任意 Python 属性，不允许把字典、操作栈、执行器或随机数发生器传给脚本。
- `models.actions.actions()` 从原生操作码、内建命令与栈词的签名生成动作目录。`entry.interfaces.Timing` 将事件限定在一次词条调用内。`entry.pls.native.Native(game).scope.complete("Get @S Status.")` 返回编译器可识别的角色成员。
- 当前范围是本机原生引擎。尚未覆盖需要挂起与恢复的玩家选择、跨事件等待、原始字典和直接操作调用栈的指令。命名事件可以用 `Operate Publish "TurnPulse"` 发出，事件监听仍由 Entry 登记。
