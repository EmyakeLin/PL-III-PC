# 林羽造型稿

## 07 · 凝神

![闭眼站立的林羽](07/LinYu-Idle.svg)

当前采用 02 和 03 共用的闭眼站姿。保留细刘海、向右舒展的长发、搭在领口的手和交叠的双脚，去掉两颊的粉色。提供[透明静态 SVG](07/LinYu-Pause.svg)、[两倍尺寸 PNG](07/LinYu-Pause.png)和[透明循环 SVG](07/LinYu-Idle.svg)。可单独在浏览器中打开循环版。关闭动态效果或只显示静帧时，使用同尺寸的静态版即可。

八秒内呼吸两次。头部、衣领和手一起升降，起伏最多 4 个绘图单位。发梢和裙角的摆动略微错开。双脚、腰带、持剑的手和原剑固定。镜头不动，眼睛始终闭合。短片里的浅色背景和地面阴影仅用于预览。

[动作代码](07/idle.mjs)直接读取 02 的凝神稿，独立 SVG 使用原生矢量动画，无需脚本或外部资源。战桌、排练场和 01 至 06 版保留原样。在 `07` 目录运行以下命令即可重新生成并检查。

```powershell
node idle.mjs
node --test idle.test.mjs
python render.py --movie LinYu-Idle-07.mp4
```

前两步只需 Node.js。最后一步使用 Python、CairoSVG 和 FFmpeg 导出 PNG 和每秒 60 帧的短片。

## 06 · 从正面转到侧面

![正面睁眼、转头中途与侧面招架](06/LinYu-Turn.png)

三格分别取自同一段动作的第 51、72、123 帧，从 0 开始计数。可以单独放大[正面](06/LinYu-Gaze.svg)和[侧面](06/LinYu-Profile.svg)，也可以看[招架全身](06/LinYu-Guard.png)。

[头部原画](06/face.mjs)用三组曲线画正面、斜侧和侧面。正面把双眼中点和下巴放在同一条中线上。转头时，远眼逐渐被鬓发和面颊遮住，鼻尖从脸内的小块阴影过渡到侧面轮廓。眼睑开合单独控制。调整脸型时，依次检查 `outline` 的轮廓、`sideShade` 的颌下阴影，再看 `features` 中的眼鼻位置。

[演出](06/scene.mjs)沿用 05 的时间轴、长发、身体和原剑。06b 调整了头和肩膀的相对位置。转头时，头部和后发一起向画面右侧移动，正面、斜侧和侧面三格的位移分别约为 0、17 和 40 个绘图单位。颈部、肩膀和镜头保持原轨迹。05 的默认画面不变。本稿仍是一次招架成功的独立预览。

在 `06` 目录运行以下命令。工具和依赖与 04 相同。

```powershell
python render.py
node --test scene.test.mjs
python render.py --close --movie LinYu-Turn-06b.mp4
python render.py --movie LinYu-Barrier-06b.mp4
```

## 05 · 看向来光

![睁眼原画和招架时的四分之三侧脸](05/LinYu-Turn.png)

左边是选定的[睁眼原画](05/LinYu-Gaze.svg)，右边是招架接触后的近景。两张脸共用一条下颌曲线的控制点，转头时耳朵、刘海、发饰、鼻尖和嘴角一起换位置。远侧眼睛收窄，始终留在面部轮廓内。去掉了颊上的粉色标记。

![林羽回收右臂，空手展开虚空障壁](05/LinYu-Guard.png)

空手从裙侧抬起，持剑的右臂退到身后。身体转过去时，裙子会短暂遮住右手和原剑。05 沿用 04 的落步、裙摆和来光，光幕跟随新的掌根轨迹。[人物分层](05/figure.mjs)、[头部原画](05/face.mjs)和[动作时序](05/scene.mjs)都由代码生成。全身和近景只变换取景框，动作共用同一时间轴。仍是独立造型稿，只演示一次招架成功。

在 `05` 目录运行以下命令。生成工具和依赖与 04 相同。

```powershell
node --test scene.test.mjs
python render.py
python render.py --movie LinYu-Barrier-05.mp4
python render.py --close --movie LinYu-Turn-05.mp4
```

## 04 · 虚空障壁

![林羽落脚后用空手挡住来光](04/LinYu-Guard.png)

取自[虚空障壁](../../_packs/emyake_lin_yu.json)（`emyake_barrier`）的第一枚招架骰。这五秒只画招架成功的一次接触。林羽看向左侧，前脚向来光迈出，后脚留在原处。前脚踏稳，空手展开光幕。光点抵达时，重心稍向后移，发梢和腰带晚一拍停下。光幕消散后收手、收步，回到凝神。

[接触瞬间的矢量稿](04/LinYu-Guard.svg)取自第 123 帧（从 0 计），即 2.05 秒。[动作时序](04/scene.mjs)和[人物曲线](04/figure.mjs)分别控制时间和造型。原剑整组沿用，站姿和动作共用[同一张脸](04/face.mjs)。这是独立造型稿，尚未接入战桌或排练场。

![原站姿闭眼和睁眼对照](04/LinYu-Standing.png)

上图专门固定原来的闭眼站姿，只有眼部变化。蓝瞳藏在上眼睑下，开合时瞳心不随眼皮移动。全身动作里先睁眼，再把视线移向来光。

在 `04` 目录用 Node.js 运行专测。导出静帧需要 Python 3.10 及以上版本和 CairoSVG，两段 1080p、60 帧每秒的短片还需要 FFmpeg。

```powershell
node --test scene.test.mjs
python render.py
python render.py --movie LinYu-Barrier-04.mp4
python render.py --standing --movie LinYu-Gaze-04.mp4
```

## 03b · 固定站姿看睁眼

![同一站姿的闭眼与睁眼对照](03/LinYu-Standing.png)

这次在 03 目录内修订，上一版保存在提交 `9b9a19f`。左边是原来的闭眼站姿，右边是[新版抬眸](03/LinYu-Gaze.png)。眼线从同一条闭眼弧线展开，蓝瞳固定在眼睑后方。睁眼不再带动头部旋转。

固定机位短片长 3.5 秒。对照两边的眉线、下巴、手指和发饰，开合时这些位置应该完全一致。

## 抬眸与腾空

![凝神、抬眸、起跳、腾空四帧的等大对照](03/LinYu-Faces.png)

从左到右取自六秒循环的第 0、75、159、208 帧。林羽先抬眼，起跳时仍看向前方，手臂舒展后合眼。脸型、眼角、眉线、颊色和嘴角沿用 02 的凝神稿。只让眼睑抬落，露出一线蓝瞳。身体的动势由肩腰、袖口、裙摆和发梢带出。

[全身合稿](03/LinYu-Study.png) · [凝神](03/LinYu-Pause.svg) · [抬眸](03/LinYu-Gaze.svg) · [腾空](03/LinYu-Leap.svg) · [双姿源稿](03/LinYu-Duet.svg)

这次只检验同一朝向的动作和镜头推拉。两台相机共用同一段动作，近景跟随头部，另一个镜头拉远到全身。动作由矢量曲线和关节轨迹生成，逐帧沿用原剑图层。正式战桌和旧排练场仍保持原样。

### 在本地复现

在本目录的 `03` 子目录下执行。专测只需要 Node.js。导出静帧需要 Python 和 CairoSVG，导出每秒 60 帧的短片还需要 FFmpeg。

```powershell
node --test motion.test.mjs
python render.py
python render.py --movie LinYu-Standing-03b.mp4 --standing
python render.py --movie LinYu-Close-03b.mp4 --close
python render.py --movie LinYu-Motion-03b.mp4
```

[portraits.mjs](03/portraits.mjs) 读取 02 的 SVG，用同一张脸生成 03 的造型稿。[motion.mjs](03/motion.mjs) 里的 `gaze` 控制抬眼时机，`standingFrame` 固定站姿，`frame` 接收秒数和是否跟拍。修改 03 时保留 02 原稿。

## 01 与 02 · 静态稿存档

上排为存档 01，下排为修订稿 02。从左到右依次为凝神、抬眸和腾空。

![两版眉眼和刘海对照](LinYu-Faces-01-02.png)

| 版本 | 全身预览 | 透明底 SVG 源稿 |
| --- | --- | --- |
| 初稿 01 · 本地提交 `b021f0a` | [凝神与腾空](01/LinYu-Study.png) | [凝神](01/LinYu-Pause.svg) · [抬眸](01/LinYu-Gaze.svg) · [腾空](01/LinYu-Leap.svg) |
| 修订稿 02 · 眉眼与头发 | [凝神与腾空](02/LinYu-Study.png) | [凝神](02/LinYu-Pause.svg) · [抬眸](02/LinYu-Gaze.svg) · [腾空](02/LinYu-Leap.svg) |

每张源稿旁有同名 PNG。`LinYu-Duet.svg` 为两姿合稿，含背景。两版都沿用[原版林羽棋子](../../_packs/sprites/emyake_lin_yu.svg)中的 `bone_weapon` 和原有渐变。站姿和腾空各自保留 01 的位置、角度与等比缩放。

这两版是静态造型稿。游戏战桌和排练场均尚未加载这些文件。
