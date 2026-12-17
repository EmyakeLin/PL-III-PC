# 用 PLScript 写一个角色

[primer.json](primer.json) 含一个普通角色和三张技能卡。人物数值、费用、骰面和触发时机沿用原生卡包格式。每条脚本写在一行，固定伤害直接印在骰子上。示例单独存放，默认选角名单不变。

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
| 目标一方所有存活角色的烧伤 | `Get @T-A Effect.Burn` | 求和，共享效果池只算一次 |
| 当前事件的手牌变化前张数 | `Get @G Status.Event | Get Inst Status.PreviousCount -> Val-Old` | 用在 `on_hand_changed` |

`@O` 始终指当前词条挂在哪个对象上。`@C`、`@D` 和 `@T` 依赖触发时机。单方面使用技能时有可能还没确定目标。示例中的 Spark 先在 `on_skill_use` 记录是否拥有能源。

`Get @S Effect.Energy | Set Status.Bool-Charged = Val >= 1 -> @O`

Spark 的骰子上有两条 `on_dice_hit`。第一条读取卡上的记录，满足条件就施加烧伤。

`Get @C Status.Bool-Charged | Apply Effect.Burn +2 -> @T If Bool`

第二条按骰子点数结算伤害，只有这条操作标记了 `"damage_part": true`。仅结算效果时仍能施加烧伤，仅结算伤害部分时只执行第二条。

`Get @O Status.Value | Operate Damage Val -> @T`

固定伤害可以像 Recover 一样直接写 `"entries": ["1"]`。同一颗骰子也能有独立的命中词条。例如下面的骰子在没有护盾和修正时，完整命中造成 5 点伤害。仅结算效果时造成 2 点，仅结算伤害部分时造成 3 点。

```json
{
  "type": "slash", "level": 2,
  "entries": [
    "3",
    {"trigger": "on_dice_hit", "operation": {"plscript": "Operate Damage 2 -> @T"}}
  ]
}
```

直接写 `"2穿甲"` 可指定印刷伤害等级。普通词条里的 `Operate Damage` 不会自动附上伤害部分标记。`@T-A` 只决定目标范围。

## 被命中后，给攻击者施加烧伤

把下面这条被动放在 B 身上。A 命中 B 时，`@S` 指持有被动的 B，`@T` 指被命中的 B，`@F` 指这次命中的来源 A。由 B 向 A 施加两层烧伤。

```json
{
  "trigger": "AFTER RESOLVE_HIT",
  "subject": "target",
  "operation": {"plscript": "Apply Effect.Burn +2 -> @F"}
}
```

一次命中含两段伤害时，以上被动只触发一次。若改为 `AFTER DAMAGE`，则每段伤害都会触发一次。若 C 以 `any` 监听同一次命中，`@S` 指 C，`@F` 仍指 A，`@T` 仍指 B。

| 引用 | 含义 | 示例 |
| --- | --- | --- |
| `@F` | 当前词条观察到的事件来源角色 | `Get @F Status.HP` |
| `@F-P` | 来源角色所属玩家 | `Get @F-P Status.HandCount` |
| `@F-A` | 来源方按队伍顺序排列的存活角色 | `Apply Effect.Burn +2 -> @F-A` |

来源取自当前事件的 `Status.Source`，可能是友方或自己，也可能与伤害归属者不同。读取来源方的手牌张数不会开放其手牌内容。以上引用本身保留原有裸值，显式 `Get` 照常写入结果。

部分玩家级费用事件没有来源角色，此时 `@F`、`@F-P` 均为 `None`，`@F-A` 为空名单。`Apply` 需要具体角色。可能无来源时，给动作加上判断。

`Apply Effect.Burn +2 -> @F If @F != None`

同一事件里，分支、循环、公共段和选择恢复都保留来源。等到下一次事件后，`@F` 随事件更新。需要保留这次来源时，可以先存到具名变量。

`Set Inst-Old = @F | On Pulse: | Apply Effect.Burn +1 -> Inst-Old If Inst-Old != None | Apply Effect.Burn +2 -> @F If @F != None`

若只想下一回合给本次命中的来源施加烧伤，可写 `Apply Effect.Burn +2 -> @F After Turn +1`。这次预约会在登记时确定接收者。

## 读取、计算和记录

裸结果按类型进入 `Val`、`Bool`、`Inst` 或 `List`。显式保存到带名字的变量会保留原来的裸值。数值和布尔不能混存。原生枚举与文本标识可放在 `Inst` 中比较。列表冻结集合成员和次序，列表里的角色、牌等仍指向真实实例。

省略数值时，上一步必须刚产生裸 `Val`。例如 `Get @S Status.HP | Min 2` 可以省略。中间插入显式赋值后，应写 `Get @S Status.HP | Set Val1 = 3 | Min Val, 2`。在可能跳过的 `If`、分支、选项或空循环中首次赋值的变量，不能直接在外面使用。先给默认值，或在每条能继续执行的路径上赋值。

`Get @S [Status.MaxHP - Status.HP] | Min 2 | Operate Heal Val -> @S`

`Get @S-P Status.Hand | Set Val1 = 0 | Loop [List] -> Inst-Card | Get Inst-Card Status.Cost | Val1 + Val -> Val1 | Loop-End`

`Get @S Status.TurnState -> Inst-Turn | Get Inst-Turn Status.Val-Used ?? 0 | Val + 1 | Set Status.Val-Used = Val -> Inst-Turn`

`Set Status.` 只允许保存带类型的自定义记录。角色记录跟随角色，`TurnState` 记录下一回合重置，卡牌与骰子记录跟随原生使用状态。未设置的记录为空。实际层数为零时 `Get @S Effect.Burn` 得到 0。拼错成员、找不到效果或无权读取会报错，`??` 只处理空值。

`Apply Effect.Burn +3 -> @T | Log -> Val-Added`

单次动作的 `Log` 只能紧跟该动作。`Log Val-Added` 和 `Log -> Val-Added` 都保存到同一个变量。`Apply` 返回实际增量，`Spend:Full` 未足额支付时得到空值。`Operate Draw 1` 返回实际抽到的张数，`Operate Damage 2 -> @T` 返回实际生命损失。

## 选择、公共段和等待

下面是词条的 `operation`。选中后执行固定选项里的公共段，再回到选择后的下一节。放弃可选菜单会结束这次选择链。

```json
{
  "plscript": "Choose Gift | Publish Done",
  "runs": {"Demo.Gift": "Apply Effect.Energy +1 -> @S"},
  "choices": {
    "Gift": {
      "optional": true,
      "options": [{"id": "take", "label": "获得一层能源", "then": {"plscript": "Run Demo.Gift"}}]
    }
  }
}
```

已有命名事件可以用 `On Done: | Operate Draw 1` 等待同包下一次 `Publish Done`。等待必须先登记。原生管线头也可接续同一条脚本，例如从骰子使用时登记以下操作。

`Before Dice.Hit: | Adjust HitDamage +2 | On Dice.Hit: | Apply Effect.Burn +1 -> @T`

前一段在这颗骰子命中前修正伤害，后一段等到命中时再施加烧伤。管线头须来自 `pipeline.timings.wait_headers()`。沿用的 `Hit`、`Turn`、`Duel` 是保留简写，给自定义事件取名时避开这三个名字。要单独推迟一次动作，可写 `Apply Effect.Energy +1 -> @S After Turn +1`。`Cancel` 只结束本链，`Break` 和 `Continue` 只作用于当前循环。

## 如何让角色执行动作

见 [Operate 写法与回执](OPERATE.md)。输入 `Operate ` 后可从原生操作签名取得名称、参数顺序和类型。例如 `Operate NextDieOnCard -> @C | Log -> Inst-Next | Operate DieLevelAdd 2 -> Inst-Next If Inst-Next != None` 先取得当前卡的下一颗骰子，再给它加两级。

## 如何发现可读信息

- `models.observations.members(type)` 提供原生静态成员、输入、结果和可见性。英文成员名从声明直接生成，区分大小写。新增加的持久数据在原生对象上标注类型，纯计算用 `@fact`。集合会派生数量查询。生成的同名拼写冲突会报错。
- `View.discover(instance)` 和 `View.read(instance, key, *inputs)` 按观察者限制读取。事件成员来自当前上下文。牌区内容仅所属玩家能读取。接口不会遍历任意 Python 属性，不允许把字典、操作栈、执行器或随机数发生器传给脚本。
- `View.write(ctx, instance, key, value)` 根据原生记录签名写入当前包的带类型记录。可读取的普通字段不会因此变成可写字段。
- `models.actions.actions()` 从原生操作码、内建命令与栈词的签名生成动作目录。`entry.interfaces.Timing` 将事件限定在一次词条调用内。`entry.pls.native.Native(game).scope.complete("Get @S Status.")` 返回编译器可识别的角色成员。
- `pipeline.timings.entry_triggers()` 提供原生词条监听目录。`community_entry_triggers()` 和 `wait_headers(community=True)` 给出社区可使用的入口。能监听一次结算不代表能直接调用内部指令或改写结算结果。
