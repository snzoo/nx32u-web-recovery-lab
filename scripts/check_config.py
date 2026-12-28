"""Fail build if Kconfig silently drops a safety-critical option."""
import pathlib
import sys

u = pathlib.Path(sys.argv[1])
text = (u / ".config").read_text()
on = ["MEDIATEK_BOOTMENU", "MTK_BOOTMENU_MTD", "MTK_WEB_FAILSAFE", "WEBUI_FAILSAFE",
      "WEBUI_FAILSAFE_BACKUP", "ENV_IS_NOWHERE", "SHA256", "CMD_HASH",
      "ENV_USE_DEFAULT_ENV_TEXT_FILE", "AUTOBOOT"]
off = ["ENV_IS_IN_UBI", "ENV_IS_IN_MTD", "ENV_IS_IN_SPI_FLASH", "USE_PREBOOT",
       "ENABLE_NAND_NMBM", "MEDIATEK_MULTI_MTD_LAYOUT", "MTD_UBI_FASTMAP",
       "WEBUI_FAILSAFE_FLASH", "WEBUI_FAILSAFE_NAND_RAW", "WEBUI_FAILSAFE_CONSOLE",
       "WEBUI_FAILSAFE_ENV", "WEBUI_FAILSAFE_FACTORY", "WEBUI_FAILSAFE_SIMG",
       "WEBUI_FAILSAFE_UBI", "MTK_TELNETD", "NETCONSOLE"]
for key in on:
    if f"CONFIG_{key}=y\n" not in text:
        raise SystemExit(f"Required option missing after olddefconfig: {key}")
for key in off:
    if f"CONFIG_{key}=y\n" in text:
        raise SystemExit(f"Forbidden option enabled: {key}")
for entry in ['CONFIG_DEFAULT_DEVICE_TREE="mediatek/openwrt/mt7981-netis_nx32u"',
              'CONFIG_TEXT_BASE=0x41e00000', 'CONFIG_SYS_LOAD_ADDR=0x46000000',
              'CONFIG_ENV_DEFAULT_ENV_TEXT_FILE="defenvs/nx32u_web_recovery_env"']:
    if entry + "\n" not in text:
        raise SystemExit(f"Required configuration changed: {entry}")
env = (u / "defenvs/nx32u_web_recovery_env").read_text()
expected = (pathlib.Path(__file__).resolve().parents[1] / "profile/recovery.env").read_text()
if env != expected:
    raise SystemExit("Recovery environment differs from the restricted profile")
commands = [line.partition('=')[2] for line in env.splitlines() if line.startswith('bootcmd=')]
if commands != ["httpd"]:
    raise SystemExit("Recovery bootcmd must be exactly httpd, once, in the text environment")
if any(x in env for x in ["erase", "write", "saveenv", "_firstboot", "ubi part"]):
    raise SystemExit("Recovery environment contains storage operation")
print("NX32U restricted profile config checks passed; this is not a boot test.")
