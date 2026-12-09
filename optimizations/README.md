# 可用性补丁（v2.0.1 候选）

四个补丁只改 Shell 脚本，不碰驱动、不碰 APK、不碰安装包结构。
它们修的都是「用户视角看得见的失败」：装不上、随机自己停用、卡死等重启。

| 补丁 | 文件 | 修的是什么 |
| --- | --- | --- |
| 0001 | module/customize.sh | Wi-Fi 关着时不再中止安装 |
| 0002 | module/service.sh | 「驱动还没加载」不再被当成「驱动已变更」而自动停用 |
| 0003 | runtime/radio.sh | 清掉残留 `sys.xos.exclusive`；`saved.env` 丢失也能自愈 |
| 0004 | runtime/bridge-supervisor.sh | uid 校验更严；`platform_app_36` 读属性失败时明确告警 |

## 应用

在仓库根目录：

    sh optimizations/apply.sh .
    python3 package.py

四个补丁互相独立，可以单独 `patch -p1` 或只看 diff 手动合入，也都可以单独回滚。

## 每一处为什么改

### 0001 装机不再被 Wi-Fi 状态卡住
原来是 `[ -r "$BUILD_ID_PATH" ] || abort "请打开一次 Wi-Fi 后重试"`。
原厂 WLAN 模块在部分 HyperOS 上要等 Wi-Fi 被初始化过一次才出现，于是「Wi-Fi 关着刷模块」直接失败。
现在：模块在就校验，不在就提示「本次跳过，开机重新校验」；真正的版本不匹配仍由 service.sh 拦住。

### 0002 不再把「没加载」当成「变了」
原来给 `BUILD_ID_PATH` 30 秒，超时后无条件比 hash，不等就 `restore_settings_only` +
`[⚠ 已自动停用：原厂 Wi-Fi 驱动或固件已变更]` + `exit 0`。
后果：**开机时 Wi-Fi 是关的，模块会在 30 秒后自己停用到下次开机**，而提示指向「系统更新」，用户根本对不上。

现在：
- 只有「能读到且 hash 不同」才判定变更并停用；
- 读不到时保持启用，描述为 `[⏳ 等待原厂 Wi-Fi 驱动：打开一次 Wi-Fi 后自动启用]`；
- 事件循环在未武装时用 `timeout 60 inotifyd` 每分钟醒一次重试，**打开 Wi-Fi 后自动进入 `[✅ 运行中]`，不用重启**；已武装后恢复完全阻塞，无空闲唤醒。

### 0003 两处「只能重启」的死路
1. `snapshot()` 遇到 `sys.xos.exclusive=1` 直接 `return 1`。而 `set -e` 和 EXIT trap 都在它之后，这个失败没有任何清理路径：只要出现「prop 残留但没有 saved.env」（上次会话被强杀、saved.env 被清），之后**每次 enter 都失败直到重启**。
   现在按不变式处理：没有 `saved.env` 的 1 一定是残留，清零并继续。
2. `restore()` 在「PT 驱动还在但 `saved.env` 没了」时 `return 1`。`saved.env` 放在 `/data/local/tmp`，被清理完全可能。
   现在用默认值重建设置并强制拆机：清 PT peers → 卸 wonder/PT/bridge → 解除 bind mount → 回载原厂 ko → 恢复 Wi-Fi 设置。
3. 附带：`unload_experimental()` 原本在 wonder 有 holder 时静默 `return 1`，现在把 holder 名字写进 `radio.log`。

### 0004 supervisor 的两个盲点
- `uid=$(cmd package list packages -U ... | sed ...)` 在多用户/工作资料下可能拿到多行，Java 侧 `Integer.parseInt` 直接抛。现在 `head -n 1` + 数字校验，失败时 `WARN` 并退避 60 秒，避免被 service.sh 每 5 秒重启刷日志。
- 兼容模块的 `ownsRadio()` 反射读 `sys.xos.exclusive`，SELinux 拒绝时**静默**返回 false，等于 Wi-Fi 伪装整条失效。现在 supervisor 用 `runcon u:r:platform_app_36:s0 getprop` 自检一次，拒绝就在日志里喊出来。

## 有意没动的

- **会话层时序不动**：`radio.sh enter` 的步骤顺序、PT 参数、信道配置保持原样，避免引入未验证的行为。
- **`saved_country` 依旧恒为 CN**：`snapshot()` 从来没写过它（`enter()` 里读的是死代码）。改成读 `ro.miui.region` 属于未测行为，尤其 149 信道在部分地区的合规性，留给你实测。
- **Live Photo 性能**：`movMirrored()` 为了读 4 个定点数把整个 MOV 读一遍并完整 remux 一次，`merge()` 再读一遍。一条 30 MB 前置照片在互传提交前的同步路径上要产生上百 MB 临时垃圾。这需要改 Java 并重打包 APK，不适合混在脚本补丁里。
- **内核 0007**：`wma_pt_recent_del[]` 是全局且不区分 vdev 的 8 槽环，建议加 `vdev_id` 并扩到 16-32 槽；`dp_pt_authorize()` 只写了 3 个字段，值得对着原 `cdp_peer_state_update` 逐行核一遍。这些需要真机回归，先不动。
