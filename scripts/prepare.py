"""Apply a deliberately restricted NX32U web-recovery profile to pinned source."""
import hashlib
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
COMMIT = "1d9922ed6b471dddd0740e73b065246ab0f2d48d"
RECOVERY_SHA = "6ef6dcbefea83c4c2308766a83318996e2e60e10d7594a1ff9603ac310c3b0b9"


def replace_once(path, old, new):
    data = path.read_text(encoding="utf-8")
    if data.count(old) != 1:
        raise RuntimeError(f"Source anchor changed: {path}: {old[:70]!r}")
    path.write_text(data.replace(old, new), encoding="utf-8", newline="\n")


def prepare(repo):
    u = repo / "uboot-mtk-20250711"
    common = u / "board/mediatek/common"
    # This fork appends machine-y on repeated ARM Makefile inclusion. Appending
    # /config.mk to the whole list makes GNU make include a directory as a file.
    replace_once(u / "arch/arm/Makefile", "-include $(machdirs)/config.mk",
                 "-include $(addsuffix config.mk,$(sort $(machdirs)))")
    # Strong web hooks: reject writes even when somebody submits HTTP by hand.
    (common / "failsafe.c").write_bytes((ROOT / "profile/web_guard.c").read_bytes())
    replace_once(u / "net/mtk_httpd.c",
                 "\t\t\tpdata->upload_size = cbd->datalen - hdr_size;",
                 "\t\t\tif (!pdata->upload_ptr) {\n"
                 "\t\t\t\tmtk_tcp_close_conn(cbd->conn, 1);\n"
                 "\t\t\t\treturn 1;\n\t\t\t}\n"
                 "\t\t\tpdata->upload_size = cbd->datalen - hdr_size;")
    # Also remove generic mtkupgrade targets; do not advertise writable BL2/Factory.
    replace_once(common / "bootmenu_mtd.c",
                 "\t*dpes = mtd_parts;\n\t*count = ARRAY_SIZE(mtd_parts);",
                 "\t*dpes = NULL;\n\t*count = 0;")
    # RAM upload upstream accepts arbitrary raw binaries. Pin exact recovery.
    up = u / "failsafe/modules/upgrade.c"
    replace_once(up, "#include <env.h>", "#include <env.h>\n#include <hash.h>")
    digest = ", ".join("0x" + RECOVERY_SHA[i:i+2] for i in range(0, 64, 2))
    replace_once(up, "\t\tfw_type = FW_TYPE_INITRD;\n\t\tgoto done;",
                 "\t\t{\n"
                 f"\t\t\tstatic const unsigned char expected[32] = {{{digest}}};\n"
                 "\t\t\tunsigned char actual[32];\n"
                 "\t\t\tint len = sizeof(actual);\n"
                 "\t\t\tif (fw->size != 9240576 ||\n"
                 "\t\t\t    hash_block(\"sha256\", fw->data, fw->size, actual, &len) ||\n"
                 "\t\t\t    len != sizeof(actual) || memcmp(actual, expected, sizeof(actual))) {\n"
                 "\t\t\t\tfailsafe_error(-EINVAL, \"NX32U: wrong recovery SHA256/size\");\n"
                 "\t\t\t\tgoto fail;\n\t\t\t}\n\t\t}\n"
                 "\t\tfw_type = FW_TYPE_INITRD;\n\t\tgoto done;")
    # No generic /boot probing stock UBI, which has different volume names.
    replace_once(u / "failsafe/core.c", 'run_command("mtkboardboot", 0);',
                 'printf("NX32U recovery-only profile: installed-system boot disabled\\n");')
    # Skip-bad streaming cannot represent an exact physical-address snapshot.
    # Refuse entire target if any bad block/status error, rather than shift offsets.
    backup = u / "failsafe/modules/backup.c"
    replace_once(backup, "\t\tst->mtd = tgt.mtd;",
                 "\t\tst->mtd = tgt.mtd;\n"
                 "\t\tif (st->mtd) {\n"
                 "\t\t\tloff_t off;\n"
                 "\t\t\tfor (off = 0; off < st->mtd->size; off += st->mtd->erasesize) {\n"
                 "\t\t\t\tif (mtd_block_isbad(st->mtd, off) != 0) {\n"
                 "\t\t\t\t\ttgt.mtd = NULL;\n"
                 "\t\t\t\t\tgoto bad_range;\n\t\t\t\t}\n\t\t\t}\n\t\t}\n")
    (u / "defenvs/nx32u_web_recovery_env").write_bytes((ROOT / "profile/recovery.env").read_bytes())
    base = (u / "configs-openwrt/mt7981_netis_nx32u_defconfig").read_text()
    enabled = ["MEDIATEK_BOOTMENU", "MTK_BOOTMENU_DEFAULT", "MTK_BOOTMENU_MTD",
               "MTK_WEB_FAILSAFE", "WEBUI_FAILSAFE", "WEBUI_FAILSAFE_UI_BOOTSTRAP",
               "WEBUI_FAILSAFE_ADVANCED", "WEBUI_FAILSAFE_BACKUP", "WEBUI_FAILSAFE_LOG",
               "WEBUI_FAILSAFE_I18N", "ENV_IS_NOWHERE", "SHA256", "SHA256_SOFTWARE",
               "AUTOBOOT", "USE_NETMASK"]
    disabled = ["ENV_IS_IN_UBI", "ENV_REDUNDANT", "ENV_RELOC_GD_ENV_ADDR",
                "USE_PREBOOT", "AUTOBOOT_MENU_SHOW", "AUTOBOOT_MENU_MTK_SHOW",
                "ENABLE_NAND_NMBM", "MEDIATEK_MULTI_MTD_LAYOUT", "MTD_UBI_FASTMAP",
                "WEBUI_FAILSAFE_FLASH", "WEBUI_FAILSAFE_NAND_RAW", "WEBUI_FAILSAFE_CONSOLE",
                "WEBUI_FAILSAFE_ENV", "WEBUI_FAILSAFE_FACTORY", "WEBUI_FAILSAFE_SIMG",
                "WEBUI_FAILSAFE_UBI", "MTK_TELNETD", "NETCONSOLE"]
    values = {k: "y" for k in enabled}
    values.update({k: None for k in disabled})
    # BOOTCOMMAND is unavailable with ENV_USE_DEFAULT_ENV_TEXT_FILE in Kconfig.
    # bootcmd is provided by the checked text environment, not by that symbol.
    values.update({"BOOTDELAY": "0",
                   "NETMASK": '"255.255.255.0"',
                   "ENV_DEFAULT_ENV_TEXT_FILE": '"defenvs/nx32u_web_recovery_env"'})
    lines = [line for line in base.splitlines()
             if not any(line.startswith("CONFIG_"+k+"=") or
                        line == "# CONFIG_"+k+" is not set" for k in values)]
    lines += [(f"CONFIG_{k}={v}" if v is not None else f"# CONFIG_{k} is not set")
              for k, v in values.items()]
    (u / ".config").write_text("\n".join(lines)+"\n", newline="\n")


if __name__ == "__main__":
    prepare(pathlib.Path(sys.argv[1]).resolve())
