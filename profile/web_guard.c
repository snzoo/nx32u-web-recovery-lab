// SPDX-License-Identifier: GPL-2.0-only
/* NX32U experimental recovery: no direct web flash writes. */
#include <errno.h>
#include <linux/types.h>
#include <asm/global_data.h>
#include <failsafe/fw_type.h>
#include <failsafe/error.h>
DECLARE_GLOBAL_DATA_PTR;

void *httpd_get_upload_buffer_ptr(size_t size)
{
    /* Same reserved BL31 avoidance as upstream. Bound upload to 16 MiB. */
    if (size > 0x1000000)
        return NULL;
    return (void *)(gd->ram_base + 0x6000000);
}

int failsafe_validate_image(const void *data, size_t size, failsafe_fw_t fw)
{
    return failsafe_error(-EPERM,
        "NX32U: direct flash upload disabled; use pinned initramfs RAM boot");
}

int failsafe_write_image(const void *data, size_t size, failsafe_fw_t fw)
{
    return failsafe_error(-EPERM,
        "NX32U: restore/install requires the checked recovery workflow");
}
