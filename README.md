# SR2 Building Tool · AI 快速上手

在 Windows 上检查、预览或编辑 Juno: New Origins（SimpleRockets 2）的载具 XML。第一次接手，先确定用户要处理哪一份文件，以及是否需要写回。下面的命令使用 PowerShell，工作目录为本 README 所在文件夹。

## 2.0.0 · P1 统一入口

在仓库根目录使用 Python 3.10+。安装依赖用 `python -m pip install -r requirements.txt`，检查环境用 `python sr2.py doctor`。旧脚本入口仍可用。

| 命令 | 用途 |
| --- | --- |
| `python sr2.py info craft.xml` | 查看结构和基线 SHA256 |
| `python sr2.py audit craft.xml --json` | 结构、数值、引用和连接审计 |
| `python sr2.py diff old.xml new.xml --json` | 完整输出 XML 路径和前后值。人读版最多展示 50 条 |
| `python sr2.py render craft.xml -o preview.png` | 离线预览 |
| `python sr2.py geometry craft.xml -o contact.csv --tol 0.001` | 近似包围盒接触检查 |
| `python sr2.py apply craft.xml --script edit.py --expect-sha256 HASH --dry-run` | 预演，正式写回时移除 --dry-run 并指定 --backup-dir |
| `python -m unittest discover -s tests -v` | 仅使用临时合成样例运行回归测试 |

差分按零件 ID、连接内容和重复次数比较，保留程序指令顺序。忽略属性顺序和缩进。其他子节点按顺序对比，数字格式变化会报告。不会判断两个程序的运行效果是否相同。
预演和写回都验证序列化后的候选文件。ERROR 阻止替换，WARN 需复核。只运行可信脚本，预演无法阻止 Python 脚本自身的文件操作。修改游戏存档统一走 apply，底层 Craft.save 仅用于导出工作副本。离线通过不代表游戏实测通过。

## Mesh2Craft 兼容导入（实验）

优先用 `python sr2.py mesh hull.obj --template core.xml --max-parts 12000 -o result.xml` 控制全舰总件数。模板中先保留所需的指令舱、供电、执行机构、程序和灯光。核对模板零件与输出中的同 ID 零件及其内部连接。不要把原版面数当作全舰件数。仅旧版 --target 模式使用额外的减面依赖。

使用三角化 OBJ。查看[减件、保形与导入说明](references/mesh.md)。`python sr2.py mesh model.obj --target 12000 -o reduced.obj` 生成供原 Mod 导入的网格。加 `--template base.xml` 并将输出改为新的 XML，可直接生成原版机身面板。使用 --target 前安装 `requirements-mesh.txt`。按实际输出数评估预算，保留原件并验证轮廓、接缝和局部细节。

## 第一次使用

下载完整仓库，保留 SKILL.md、scripts 和 references 的相对位置。在助手中启用此技能，附上 XML 并说明目标即可。例如：

> 请检查附件中的载具是否有断连，列出相关零件 ID，保持原文件不变。

也可复制[通用提示词](references/directives_full.txt)。旧版提示中的历史工作目录可以直接删去。无需作者的文件、历史会话或本机游戏安装。

| 用户的目标 | 首先打开 | 完成时交付 |
| --- | --- | --- |
| 合件、关节、控制、舱内交互 | [分项验收](references/integration.md) | 变更边界、测试结果和未验证项 |
| 找断连、核对结构 | [体检器](scripts/audit_craft.py) | 零件 ID、所在子树、问题范围 |
| 看外形、对比参考 | [渲染器](scripts/render_craft.py) | 同角度、同尺度的前后视图与近似项 |
| 改造、镜像、移植程序 | [操作规范](SKILL.md) · [XML 速查](references/craft_xml_format.md) · [工具库](scripts/craftlib.py) | 变更范围、验证结果、备份位置 |
| 游戏闪退、栈预留 | [诊断指南](references/stack-overflow.md) | 日志证据与处理结果。仅诊断时保留游戏程序和存档原样 |

## 1　定位文件，只读检查

已拿到 XML 时，在 PowerShell 中运行下面的命令并输入文件完整路径（不加引号）。若需要先找存档，可用 Windows 默认目录列出候选。自定义目录或其他系统直接使用实际 XML 路径。

```powershell
$env:PYTHONIOENCODING = 'utf-8'
python -c "import sys, numpy, PIL; print(sys.executable)"
if ($env:OS -eq 'Windows_NT') { $designs = Join-Path $HOME 'AppData\LocalLow\Jundroo\SimpleRockets 2\UserData\CraftDesigns'
  if (Test-Path -LiteralPath $designs -PathType Container) { Get-ChildItem -LiteralPath $designs -Filter *.xml -File | Select-Object FullName } }
```

以下命令会提示输入目标文件，并使用独立临时目录保存预览。缺少依赖时可运行 `python -m pip install numpy pillow`。

```powershell
$craft = (Resolve-Path -LiteralPath (Read-Host 'XML 完整路径') -ErrorAction Stop).Path
$work = Join-Path ([IO.Path]::GetTempPath()) ('sr2-' + [guid]::NewGuid())
New-Item -ItemType Directory -Path $work | Out-Null
$baseline = (Get-FileHash -LiteralPath $craft -Algorithm SHA256).Hash
python scripts/edit_craft.py info $craft
if ($LASTEXITCODE -ne 0) { throw "请核对 XML 文件和 Python 环境" }
python scripts/audit_craft.py $craft
python scripts/render_craft.py $craft -o "$work/before.png" --views front,side,top,iso --fit global
```

只做检查或预览时，到这里即可。检查同一载具的两版时，分别记录哈希。编号可能复用，按类型、位置、父子连接和局部轴交叉确认。

## 2　准备局部修改

先读[建模规则](references/modeling_rules.md)。只交付副本时，先复制到工作区并将 $craft 指向副本。对镜像件核对左右对应、转轴、输入和运动净空。迁移程序时同步检查零件引用。

在工作目录创建 edit.py，入口为 `def main(craft, helpers):`。craft 是当前设计，helpers 是 craftlib 模块。只修改内存中的目标对象，交给工具保存。预演仍会导入并执行脚本，先确认没有顶层写文件、启动程序或其它副作用。

```powershell
$edit = Join-Path $work 'edit.py'
python scripts/edit_craft.py apply $craft --script $edit --expect-sha256 $baseline --dry-run
```

## 3　授权后写回并回读

仅在用户要求修改、预演成功且已核对变更范围后执行。若提示 baseline changed 或 save changed，重新读取最新档，比较差异并重做预演。保留旧哈希有助于发现游戏内的新修改。

```powershell
python scripts/edit_craft.py apply $craft --script $edit --expect-sha256 $baseline --backup-dir "$work/backups"
if ($LASTEXITCODE -ne 0) { throw '写回未完成，请检查上方输出' }
python scripts/edit_craft.py info $craft
if ($LASTEXITCODE -ne 0) { throw "请核对 XML 文件和 Python 环境" }
python scripts/audit_craft.py $craft
python scripts/render_craft.py $craft -o "$work/after.png" --views front,side,top,iso --fit global
```

回读时对比新增、移除和修改的零件，复核连接、对称、程序引用和几何接触。外形尺寸变化时重新核对两次渲染的比例尺。报告中注明哪些结果来自离线检查、哪些已在游戏验证。将备份路径交给用户，长期保留的备份移到持久工作目录。
