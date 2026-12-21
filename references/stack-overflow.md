# Windows 大型载具栈溢出

## 证据顺序

1. 保留原始 XML。记录游戏版本、载具版本、零件数、是否启用模组和复现动作。先复制当前用户 LocalLow/Jundroo/SimpleRockets 2 下的 Player.log 和 Player-prev.log，重启会轮换日志。区别 StackOverflowException、原生 0xC00000FD、内存不足和普通空引用。只有 DebugLogHandler 和 RegisterUECatcher 时，日志没有给出递归源。
2. 先核对 XML 引用、连接环及深度、镜像、非有限值和重复位置。用相同操作做单变量对照，记录重复结果。零件总数、挂接度数、空间密度和物理查询树深度分别衡量。拖动视角只是复现场景。关闭模组、碰撞选项或高亮都要核实是否生效。不要为定位直接覆盖正式存档或永久删件。
3. 经用户许可，仅对目标游戏用本机调试器在首次 0xC00000FD 中断，保存异常线程上下文、调用栈及必要的本机转储。WinDbg 可用 sxe sov，继续后检查 .ecxr、kv 0n50000、lmvm UnityPlayer。按 UnityPlayer 的 CodeView PDB 文件名、GUID 和 Age 匹配 Unity 符号，按 x64 展开信息核实连续帧。裸地址频次不足以证明递归。转储可能含隐私数据且占数 GB，禁止随补丁发布。
4. 实例中 PhysicsManager::Simulate → SceneQueryManager::afterSync → AABBPruner::commit → ExtendedBucketPruner::removeMarkedObjects → IncrementalAABBTree::release → releaseNode 出现 19,455 个连续 releaseNode 帧，每帧 48 字节。物理查询树释放耗尽线程栈。同一 29,664 件存档从 1 MiB 改至 16 MiB 后通过一次加载测试。此案例不能推出通用零件上限、树退化原因或 256 MiB 已实测。无限递归要修复逻辑，独立线程可能另定栈大小。

## 已授权的有限深递归缓解

- 完全退出游戏，定位实际 Steam 库中的 SimpleRockets2.exe，核对相邻 SimpleRockets2_Data 和 UnityPlayer.dll。先记录哈希、原始值及版本。仅处理无签名、校验和为零的 Windows x64 PE32+。拒绝异常头、外来备份和更新后不匹配的文件。
- 可使用 scripts/JunoStackPatch 下的工具（Build.cmd 构建）。默认 16 MiB，按需选择更大值。手动实现时从 DOS 0x3c 读取 e_lfanew，验证 PE、Machine 0x8664、Magic 0x20b。可选头起点是 e_lfanew + 24。只改 +72 的 8 字节小端 SizeOfStackReserve，保留 +80 的 SizeOfStackCommit。预留虚拟地址与实际内存占用不同。禁止写死文件长度或绝对偏移。
- 保存原始副本，已改过的程序需找回同版本原件或明确备份基线。先比对除目标字段外所有字节，同目录临时文件验证后原子替换、回读，失败回滚。恢复前再次校验版本。Steam 更新后不得用旧备份覆盖新版。扩容只改变栈预算。
- 重启，测试同一完整载具的加载、拖动、缩放、选中高亮、重新加载和重复进入。记录测试次数及日志。静态回读和游戏验证分开报告。
