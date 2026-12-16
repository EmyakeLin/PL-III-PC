# PLScript 创作室

本目录保存创作室的编辑器、离线构建、云端适配和本地测试。游戏引擎与对战界面在仓库根目录维护。云端创作室沿用原服务基线，构建时只从游戏源码引入原生词条、战斗模型、管线、玩家模型和卡包。这里没有部署操作。

## 在仓库根目录构建离线编辑器

使用支持 ES 模块的 Node.js。拼音搜索依赖及许可证已放在 `vendor/pinyin-pro`。

```powershell
node PLScript-Studio/build.mjs --out ../PLScript-Studio-Prototype.html
node --test PLScript-Studio/tests/standards.test.mjs
python3.12 -B -m unittest tests.entry_semantics tests.test_displayer
```

需要验证滚动和选中位置时，安装 Playwright 及对应浏览器，运行 `node PLScript-Studio/tests/viewport.mjs ../PLScript-Studio-Prototype.html`。

## 在独立目录复现云端构建

这部分需要已有的私有发布基线。公开源码可以独立构建离线编辑器。云端适配脚本需要固定版本的宿主服务、旧页面模板和上一版增量清单。请使用无账户数据的本地构建副本。仓库不包含发布档、服务端运行数据或凭据。

在新的项目目录下将本仓库检出为 `V1.0.0`，并从同一提交导出同级的 `PLScript-Studio`。以下命令假设项目目录还没有同名的导出文件或子目录。

```powershell
$revision = git -C V1.0.0 rev-parse HEAD
git -C V1.0.0 archive --format=zip --output=../studio-source.zip $revision PLScript-Studio
Expand-Archive -LiteralPath ./studio-source.zip -DestinationPath .
```

构建工具读取同级 `.plscript-release` 中的下列输入。

- `workbench.zip` 的 SHA256 为 `b41833956f66ac57201365f60af531ffa0d7cb77a1195042701da8ea3feccff8`。
- `cloud-workbench/` 是无运行数据的宿主模板。它由既有的 `plscript-fba1164.zip` 源码基线叠加上述工作台档内的应用文件得到。
- `contract-studio/` 是提交版构建用来计算差异的基线。若使用 `--local` 检查工作树，比较基线改用 `flow-studio/`。

请在独立的暂存目录构建。提交版会把输出写入 `.plscript-release/flow-engine`、`.plscript-release/flow-studio` 和 `.plscript-release/flow.zip`。构建所需的引擎接口自 `98e94c7` 已包含在主分支。

```powershell
python3.12 -B PLScript-Studio/cloud/build_contract.py --revision $revision
python3.12 -B PLScript-Studio/cloud/test_release.py .plscript-release
```

`test_release.py` 调用 `tests/native-roundtrip.cjs`。两者使用 `tests/fixtures/` 中的历史词条、候选操作和原触发器集合，并另外逐张校验构建产物内的实际卡包。测试所需的固定输入只保留用到的字段。可选的浏览器自测另用 `cloud/browser.cjs`，需要 Playwright。
