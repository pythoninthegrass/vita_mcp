# Vita3K feasibility probe (TASK-001.01)

Vita3K v0.2.1 build 4377-685b80a6 on macOS, probed on 2026-11-19. Anything not observed is labeled **unverified**.

## Isolation

Setting `HOME` does not move Vita3K's data root. The first VitaShell run with `HOME` overridden wrote into the real profile (`~/Library/Application Support/Vita3K/Vita3K`).

What works: copy `Vita3K.app`, then create a `portable/` directory next to the copy. On Apple platforms the portable path is the executable's directory four levels up plus `portable` (`vita3k/app/src/app_init.cpp`). When it exists, `fs/`, `vita3k.log`, `config.yml`, `cache/` and `gui-configs/` all live inside it. The copy needs `os0`, `sa0` and `vs0` (firmware) placed in `portable/fs/`, and a `config.yml` without `pref-path`. The real `vita3k.log` kept the same mtime and size across the isolated runs.

## Probe 1: VitaShell

Command: `Vita3K --frontend sdl -w VitaShell.vpk` (copy of the VPK from the share).

- The CLI installs the VPK and boots it in the same run: `VitaShell (App) [VITASHELL] installed successfully!`, `Content installed, will auto-boot: VITASHELL`, `Game started: VitaShell (VITASHELL)`.
- It ran for 40 s until killed by `timeout`, with no crash.
- taiHEN is an HLE module: `taiHEN: HLE module initialized`.
- Hard errors: `Import function for NID 0x8612B243 not found` and `Import function for NID 0x6C5AB07F not found`, preceded by `sceIoDevctl returned SCE_ERROR_ERRNO_EINVAL (0x80010016)`.
- Many `Unimplemented` or `Stubbed` imports, among them `sceAppMgrUmount`, `sceShellUtilLock`, `sceNetCtlInit` (stub), `scePromoterUtilityInit`.
- VitaShell created `ux0:VitaShell/*` and then failed to stat its theme and language files (`Missing file ... ux0/VitaShell/language/english_us.txt`).
- The file browser, `ux0:` listing and settings were not looked at. **Unverified.**

## Probe 2: vita_ssh server (ROM000070)

Build: the existing `build/ssh_server_vita.vpk` in the vita_ssh checkout (built 2026-11-19 02:25), not rebuilt. That checkout had uncommitted changes, so the VPK may not match HEAD.

Setup: test ed25519 key in `fs/ux0/data/home/.ssh/authorized_keys`. Command: `Vita3K --frontend sdl -w ssh_server_vita.vpk`.

Result: **vitasshd does not run under Vita3K v0.2.1.** It installs and starts, then exits during network module load, so nothing binds a port (neither 22 nor 2222) and `ssh -p 2222` was not attempted. `sshd.log`:

```text
display and font ready (libssh 0.12.2)
Loading network modules...
Error loading SceNetCtl: 0xC05A1000
error: network modules failed to load
stopped
```

`vita3k.log` at the same moment:

```text
Loading module "vs0:sys/external/libnet.suprx"
Module libnet is HLE. Skipping load.
Loading module "vs0:sys/external/libnetctl.suprx"
Module libnetctl is HLE. Skipping load.
Import function for NID 0xE87D1777 not found (thread name: sshd, ...)
```

NID 0xE87D1777 is `ksceSblACMgrIsDevelopmentMode` (vita-headers `db/360/SceSblACMgr.yml`). The likely cause is that Vita3K runs the firmware's own `sysmodule.skprx`, which calls that kernel export while loading `SCE_SYSMODULE_NET_CTL`, and Vita3K does not provide it. That cause is **unverified**: I did not trace the caller.

Consequence for the parent task: TASK-001.05, .09 and .10 (SSH tools, replica pull) cannot be built against the emulated vitasshd as things stand.

## Probe 3: vita_ssh client (ROM000069)

Command: `Vita3K --frontend sdl -w ssh_client_vita.vpk`. It installs, boots (`VitaSSH (App) [ROM000069] installed successfully!`, `Game started: VitaSSH (ROM000069)`) and renders its menu (PROFILES, ABOUT, EXIT).

Keyboard input reaches it. With the window frontmost, a held ArrowDown (`key down 125`, 0.15 s delay, `key up 125` through System Events) moved the selection from PROFILES to ABOUT, confirmed by screenshot. `screencapture` and System Events worked from the iTerm2 host, so Screen Recording and Accessibility are granted there.

Two things that did not work: a bare `key code 125` (an instantaneous tap) left the selection unchanged, and focus fell back to iTerm2 between separate `osascript` calls. Whether the tap or the lost focus caused the miss is **unverified**; assert focus and hold the key in the same `osascript` call. Default key map (`config.yml`): arrows are the D-pad, X is cross, C is circle, Z is square, V is triangle, Enter is start, Right Shift is select.

## Probe 4: open questions

- Install without launch: no CLI flag does it. `main.cpp` installs a `.vpk`, `.zip` or folder and then sets `run_app_path` to the installed `gd` title, so the SDL frontend always boots it (the Qt frontend also honors `run_app_path`, per `main_window.cpp`; not run). What works: unzip the VPK into `fs/ux0/app/<TITLEID>` and start it with `-r <TITLEID>`. Observed: `unzip` into `fs/ux0/app/ROM000069`, then `Vita3K --frontend sdl -w -r ROM000069` logged `Game started: VitaSSH (ROM000069)`.
- taiHEN plugins: loaded. Config is read from `ux0:tai/config.txt` first, then `ur0:tai/config.txt` (source). Test config at `fs/ur0/tai/config.txt`:

  ```text
  *KERNEL
  ur0:tai/missing.skprx
  *ROM000069
  ur0:tai/pngshot.suprx
  ```

  Log: `taiHEN: loaded config.txt with 2 sections`, `taiHEN: failed to load kernel plugin: ur0:tai/missing.skprx (error -2147418110)`, `taiHEN: loading plugin for ROM000069: ur0:tai/pngshot.suprx`, `Module pngshot (at "ur0:tai/pngshot.suprx") module_start returned 0x0`. A missing plugin logs an error and the title still starts. Sections are `*KERNEL` and `*<TITLEID>`; `parse_taihen_config` has no special case for `*ALL` (source; not tested). Only the user plugin `pngshot.suprx` was tried, so kernel plugins that load are **unverified**.
- Installed firmware version: not determined. Vita3K only prints it when it installs a PUP (`Firmware Version: 0x...`), and `sceKernelGetSystemSwVersion` is `UNIMPLEMENTED`. The share's `PSP2UPDAT.PUP` header reads 0x03600000 (3.60), but that this is the PUP installed in the profile is **unverified**.

## Probe 5: lifecycle tools against the real profile

Run on 2026-11-19 against the real data root, with `-w` on every launch, an empty `fs/ux0/app` and no other state beyond the installed firmware. `config.yml` kept its mtime.

- `vita3k.log` is truncated on every process start: it fell from 21742 bytes to 81 when `Vita3K -d` ran. A byte offset recorded before a launch therefore points past the new log's head, so the tools delete the stale log before spawning and read from the start.
- A GUI instance left idle for hours ignored SIGTERM for 15 s and needed SIGKILL. The freshly launched VitaSSH exited on SIGTERM.
- `-w --frontend sdl <vpk>` installed `ROM000069` and logged the `installed successfully` line, then `Game started` for the auto-boot. A following `-r ROM000069` run logged `Game started` again.
- `-w -d ROM000069` exited 0 and logged `App successfully deleted 'ROM000069' [VitaSSH]`; `fs/ux0/app` was empty afterwards.
