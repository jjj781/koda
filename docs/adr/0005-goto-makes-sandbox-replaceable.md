# goto 让 Sandbox 根从静态边界变为会话内可变（替换式）边界

引入 worktree 编排后，`goto` 切换活跃 worktree 会改变后续文件类工具的基准 cwd。由于 `git worktree add` 的惯例用法是把新 worktree 建在仓库**外**，若 Sandbox 根仍固守"启动期一次算定的 Git 仓库根"，worktree 内的写文件操作会全部被判越界——worktree 的仓库外用法与 Koda"越界写需确认"的旧约束直接冲突。

我们决定：Sandbox 根从静态边界变为**会话内可变的替换式边界**——`goto` 某个 worktree 后，该 worktree 的根成为当前 Sandbox 根，**原仓库根（主 worktree）永远保留在允许集内**；边界只跟当前活跃者走（goto 过/创建过都不累加，离开即收回）。这样仓库外 worktree 内的写文件操作不再越界，git worktree 越界创建的正常用法得以保留。

弃用的备选：**限仓库内定点创建**（如 `.koda/worktrees/<name>/`）——不扩大边界、与安全哲学更贴，但偏离 git worktree 在并列目录并行分支的惯例用法，被弃。

代价：`sandbox.py` 从"纯函数式、启动期探测一次"的只读探测器，变为携带会话级可变状态。读代码者会困惑"为什么 goto 能动 Sandbox"，故记此 ADR。下游 `read_file`/`write_file`/`execute` 均改为以 WorktreeManager 暴露的当前 Sandbox 根集（活跃 worktree 根 + 原仓库根）为准。