/*
 * display - the Letter Know OLED (SSD1306, 128x64).
 *
 * Layout:
 *   rows  0-31  "MAIL!" or "Empty" in the 20x32 font
 *   rows 32-47  "21.3C  45%"      in the 10x16 font
 *   rows 48-63  "dist 213mm"      in the 10x16 font
 */

#include "display.h"

#include <stdio.h>

#include <zephyr/device.h>
#include <zephyr/display/cfb.h>
#include <zephyr/drivers/display.h>
#include <zephyr/logging/log.h>

#include "hooks/hooks.h"

LOG_MODULE_REGISTER(display, LOG_LEVEL_INF);

#define BIG_FONT_HEIGHT   32
#define SMALL_FONT_HEIGHT 16

static const struct device *const oled = DEVICE_DT_GET(DT_CHOSEN(zephyr_display));
static bool ready;
static int big_font = -1;
static int small_font = -1;

bool display_init(void)
{
    if (!device_is_ready(oled)) {
        LOG_WRN("OLED: NOT FOUND");
        return false;
    }

    note_platform_i2c_lock();
    int err = cfb_framebuffer_init(oled);
    if (err == 0) {
        err = display_blanking_off(oled);
    }
    note_platform_i2c_unlock();
    if (err != 0) {
        LOG_ERR("OLED init failed: %d", err);
        return false;
    }

    // Pick fonts by height rather than relying on their link order.
    int count = cfb_get_numof_fonts(oled);
    for (int i = 0; i < count; i++) {
        uint8_t w, h;
        if (cfb_get_font_size(oled, i, &w, &h) != 0) {
            continue;
        }
        if (h == BIG_FONT_HEIGHT) {
            big_font = i;
        } else if (h == SMALL_FONT_HEIGHT) {
            small_font = i;
        }
    }
    if (big_font < 0 || small_font < 0) {
        LOG_ERR("OLED fonts missing (big %d, small %d)", big_font, small_font);
        return false;
    }

    ready = true;
    LOG_INF("OLED: ready");
    return true;
}

void display_show(const struct display_state *s)
{
    if (!ready) {
        return;
    }

    char line[24];

    cfb_framebuffer_clear(oled, false);

    cfb_framebuffer_set_font(oled, big_font);
    cfb_print(oled, s->mail ? "MAIL!" : "Empty", 0, 0);

    cfb_framebuffer_set_font(oled, small_font);
    if (s->have_env) {
        snprintf(line, sizeof(line), "%.1fC %3.0f%%", (double)s->temp_c, (double)s->humidity);
    } else {
        snprintf(line, sizeof(line), "no temp");
    }
    cfb_print(oled, line, 0, BIG_FONT_HEIGHT);

    if (s->have_distance) {
        snprintf(line, sizeof(line), "dist %dmm", (int)s->distance_mm);
    } else {
        snprintf(line, sizeof(line), "dist --");
    }
    cfb_print(oled, line, 0, BIG_FONT_HEIGHT + SMALL_FONT_HEIGHT);

    // Only the flush touches the bus.
    note_platform_i2c_lock();
    int err = cfb_framebuffer_finalize(oled);
    note_platform_i2c_unlock();
    if (err != 0) {
        LOG_WRN("OLED update failed: %d", err);
    }
}
