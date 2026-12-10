#!/system/bin/sh
# Boot-time service: safety checks, then keep the XosBridge supervisor running while the module is enabled.
# Event-driven (inotify on the module dir for disable/remove); no periodic polling, so no idle wakeups.
MODDIR=${0%/*}
. "$MODDIR/common.sh"
[ -n "$BB" ] || exit 1

BASE_DESC="小米 17 系列 / K90 Pro Max 原生 AirDrop：iPhone 隔空投送双向互传，Live Photo 合成动态照片。不修改系统分区。"
set_desc() {
 awk -v d="$1 $BASE_DESC" '/^description=/ { print "description=" d; next } { print }' \
  "$MODDIR/module.prop" > "$MODDIR/module.prop.tmp" && mv "$MODDIR/module.prop.tmp" "$MODDIR/module.prop"
}

i=0
while [ "$i" -lt 180 ]; do
 [ "$(getprop sys.boot_completed)" = 1 ] && pm path "$MISHARE_PKG" >/dev/null 2>&1 && break
 i=$((i + 1)); sleep 1
done

mkdir -p "$NATIVE_DIR" "$RUNTIME_DIR/state"
chmod 700 "$NATIVE_DIR"
trim_log "$MODULE_LOG"
trim_log "$RUNTIME_DIR/state/radio.log"
trim_log "$RUNTIME_DIR/state/supervisor.log"
trim_log "$NATIVE_DIR/owly-bridge.log"
mlog "boot: service start"

# Never load our driver after an OTA changed the kernel or the stock Wi-Fi driver/firmware.
if ! kernel_ok "$(uname -r)"; then
 restore_settings_only
 mlog "kernel changed to $(uname -r); disabled"
 set_desc "[⚠ 已自动停用：内核已变更]"
 exit 0
fi
if [ "$(sha_of "$STOCK_AMSS")" != "$STOCK_AMSS_SHA" ]; then
 restore_settings_only
 mlog "stock Wi-Fi firmware changed; disabled"
 set_desc "[⚠ 已自动停用：原厂 Wi-Fi 固件已变更]"
 exit 0
fi
# On HyperOS the stock WLAN module may not be loaded until Wi-Fi is switched on once.
# Only a readable build-id that does not match our allowlist means a real OTA driver change;
# if the module is not loaded yet we stay armed and re-verify as soon as it appears.
if [ -r "$BUILD_ID_PATH" ] && [ ! -e /sys/module/qca_cld3_peach_v2/parameters/pt_activate ] && \
   ! stock_note_ok "$(sha_of "$BUILD_ID_PATH")"; then
 restore_settings_only
 mlog "stock Wi-Fi driver changed; disabled"
 set_desc "[⚠ 已自动停用：原厂 Wi-Fi 驱动已变更]"
 exit 0
fi

if ! sync_runtime "$MODDIR/payload"; then
 mlog "runtime sync failed"
 set_desc "[⚠ 运行文件损坏，请重新安装]"
 exit 0
fi

# A session that was open when the phone rebooted: put Wi-Fi settings back (radio.sh sees the new boot_id).
[ -e "$NATIVE_DIR/saved.env" ] && radio_restore

# Keep runner pid in a file: apply_state also runs inside the inotify pipeline subshell.
RUNNER_PID="$NATIVE_DIR/runner.pid"
start_runner() {
 if [ -f "$RUNNER_PID" ] && kill -0 "$(cat "$RUNNER_PID" 2>/dev/null)" 2>/dev/null; then return 0; fi
 (
  while :; do
   "$BB" nsenter -t 1 -m /system/bin/sh "$RUNTIME_DIR/bridge-supervisor.sh" \
    </dev/null >>"$NATIVE_DIR/owly-bridge.log" 2>&1
   echo "$(date '+%m-%d %H:%M:%S') supervisor exited rc=$?" >> "$MODULE_LOG"
   trim_log "$NATIVE_DIR/owly-bridge.log"
   sleep 5
  done
 ) &
 pid=$!
 echo "$pid" > "$RUNNER_PID"
 mlog "runner started ($pid)"
}

stop_runner() {
 if [ -f "$RUNNER_PID" ]; then
  kill -TERM "$(cat "$RUNNER_PID" 2>/dev/null)" 2>/dev/null
  rm -f "$RUNNER_PID"
 fi
 stop_bridge || mlog "bridge did not stop in time"
 radio_restore
}

clear_stale_exclusive() {
 [ -e "$NATIVE_DIR/saved.env" ] && return 0
 [ -e /sys/class/net/xos0 ] && return 0
 [ -e /sys/module/qca_cld3_peach_v2/parameters/pt_activate ] && return 0
 [ "$(getprop sys.xos.exclusive)" = 1 ] || return 0
 mlog "clearing stale sys.xos.exclusive"
 setprop sys.xos.exclusive 0
}

apply_state() {
 if [ -f "$MODDIR/disable" ] || [ -f "$MODDIR/remove" ]; then
  stop_runner
  unload_idle || mlog "idle modules busy"
  if [ -f "$MODDIR/remove" ]; then set_desc "[🗑 将在重启后卸载]"; else set_desc "[⏸ 已停用]"; fi
  mlog "paused"
 else
  if [ ! -r "$BUILD_ID_PATH" ] || [ ! -e /sys/module/qca_cld3_peach_v2 ]; then
   mlog "stock WLAN module not loaded yet; armed, waiting for Wi-Fi"
   set_desc "[⏳ 等待原厂 Wi-Fi 驱动：打开一次 Wi-Fi 后自动启用]"
   return 0
  fi
  if [ ! -e /sys/module/qca_cld3_peach_v2/parameters/pt_activate ]; then
   if ! stock_note_ok "$(sha_of "$BUILD_ID_PATH")" || [ "$(sha_of "$STOCK_AMSS")" != "$STOCK_AMSS_SHA" ]; then
    stop_runner
    restore_settings_only
    mlog "stock Wi-Fi driver/firmware changed; disabled"
    set_desc "[⚠ 已自动停用：原厂 Wi-Fi 驱动或固件已变更]"
    return 2
   fi
  fi
  clear_stale_exclusive
  if ! radio_idle && ! radio_idle; then
   mlog "idle modules failed to load"
   set_desc "[⚠ 空闲模块加载失败，请重启手机]"
   return 0
  fi
  start_runner
  set_desc "[✅ 运行中]"
 fi
}

apply_state || { [ "$?" = 2 ] && exit 0; }
# Block on inotify events for files created/deleted in the module dir (KSU toggles disable/remove there).
# While the stock WLAN module has not appeared yet, wake up once a minute to retry so switching Wi-Fi on
# arms the module without a reboot. Once armed, the wait is fully blocking with no idle wakeups.
while :; do
 if [ -r "$BUILD_ID_PATH" ]; then
  "$BB" inotifyd - "$MODDIR:nd" 2>/dev/null | while IFS="$(printf '\t')" read -r ev dir name; do
   case "$name" in disable|remove) apply_state ;; esac
  done
  sleep 5
 else
  "$BB" timeout 60 "$BB" inotifyd - "$MODDIR:nd" 2>/dev/null | while IFS="$(printf '\t')" read -r ev dir name; do
   case "$name" in disable|remove) apply_state ;; esac
  done
  rc=0; apply_state || rc=$?
  [ "$rc" = 2 ] && exit 0
 fi
done
