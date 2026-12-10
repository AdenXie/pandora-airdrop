# 更新日志

## v1.4.1
- 新增 KernelSU 模块页在线检测更新与一键更新支持（`module.prop` 配置 `updateJson` + 仓库 `update.json` / `CHANGELOG.md`）。
- 刷入本版本后，后续发布的新版本可直接在 KernelSU 管理器内点击更新（自动复用本地缓存固件或手机直连拉取，无需电脑）。

## v1.4.0
- 新增机型支持：小米 17 Ultra（`nezha`）（#4 / #5，感谢 @wenliu0706）。
- 吸收并加固 #7 可用性自愈补丁（感谢 @Micromai01）：
  - Wi-Fi 关闭时可正常安装与开机等待，Wi-Fi 打开后自动完成原厂驱动 `build-id` 与固件双校验并启用；
  - `service.sh` 改用 `RUNNER_PID` 文件修复启停切换子 shell 进程泄漏；
  - `radio.sh` 自动清理残留 `sys.xos.exclusive=1`，支持 `saved.env` 丢失时严格强制拆机恢复；
  - `bridge-supervisor.sh` 兼容多用户/分身下的 `MIShare` UID 解析。

## v1.3.1
- 适配 HyperOS `OS4.0.10.0.XBLCNXM` 原厂 Wi-Fi 驱动，原厂驱动 `build-id` 校验升级为多版本白名单（同时兼容 `OS4.0.6.0` / `OS4.0.8.0` / `OS4.0.10.0`）。
- `radio.sh` 在 `snapshot()` 记录本次会话前的原厂驱动 `saved_note`，`restore()` 时额外复核一致性。

## v1.3.0
- 修复小米 → Apple 被动接收端首次发现困难与 VPN/多网卡下 mDNS 出站网卡问题（#3）。
- 新增小米 17 Pro Max（`popsicle`）与 REDMI K90 Pro Max（`myron`）支持。
- 新增纯手机免电脑自动拉取三星固件（`FwFetcher`），双锁分离 `XosBridge`，`radio.sh` 开机单次校验缓存提速。
