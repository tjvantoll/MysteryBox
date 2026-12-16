/*
 * display - the Letter Know OLED (SSD1306, 128x64).
 *
 * Layout:
 *   rows  0-31  "MAIL!" or "Empty" in the 20x32 font
 *   rows 32-47  "21.3C  45%"      in the 10x16 font
 *   rows 48-63  "dist 213mm"      in the 10x16 font
 *
 * Surviving power glitches: unplugging USB while a LiPo is attached makes
 * the Notecarrier switch supplies, and the glitch can leave the panel dark
 * even though the host and the other sensors carry on. The SSD1306 still
 * reports "display on" in its status byte, so some other setting (charge
 * pump, contrast, multiplex...) was upset, and Zephyr's driver only sends
 * the panel configuration once, at boot. So before every redraw we resend
 * the whole configuration. It never turns the display off, so on a healthy
 * panel it changes nothing visible; on an upset one it restores the picture
 * within one redraw. We also read the status byte, to log a full reset.
 */

#include "display.h"

#include <stdio.h>

#include <zephyr/device.h>
#include <zephyr/display/cfb.h>
#include <zephyr/drivers/display.h>
#include <zephyr/drivers/i2c.h>
#include <zephyr/logging/log.h>

#include "hooks/hooks.h"

LOG_MODULE_REGISTER(display, LOG_LEVEL_INF);

#define BIG_FONT_HEIGHT   32
#define SMALL_FONT_HEIGHT 16

#define OLED_NODE DT_CHOSEN(zephyr_display)

// SSD1306 status byte (an I2C read with no command): bit 6 set = display off.
#define SSD1306_STATUS_DISPLAY_OFF BIT(6)
// I2C control byte: every following byte is a command.
#define SSD1306_CONTROL_COMMANDS 0x00
// Contrast the Zephyr driver applies at boot.
#define SSD1306_CONTRAST CONFIG_SSD1306_DEFAULT_CONTRAST

static const struct device *const oled = DEVICE_DT_GET(OLED_NODE);
static const struct i2c_dt_spec oled_i2c = I2C_DT_SPEC_GET(OLED_NODE);
static bool ready;
static int big_font = -1;
static int small_font = -1;

// The same panel configuration Zephyr's SSD1306 driver sends at boot, built
// from the same devicetree properties. Pixel writes set the addressing mode
// themselves, so this is everything an upset controller can be missing.
static const uint8_t ssd1306_config_cmds[] = {
    SSD1306_CONTROL_COMMANDS,
    0xd5, DT_PROP(OLED_NODE, oscillator_freq),          // clock divide / osc freq
    0xd9, DT_PROP(OLED_NODE, prechargep),               // pre-charge period
    0x40,                                               // start line 0
    0xd3, DT_PROP(OLED_NODE, display_offset),           // display offset
    0xda, DT_PROP(OLED_NODE, com_sequential) ? 0x02 : 0x12, // COM pins config
    0xa8, DT_PROP(OLED_NODE, multiplex_ratio),          // multiplex ratio
    DT_PROP(OLED_NODE, segment_remap) ? 0xa1 : 0xa0,    // segment remap
    DT_PROP(OLED_NODE, com_invdir) ? 0xc8 : 0xc0,       // COM scan direction
    0x8d, 0x14, 0x33,                                   // charge pump on, 9.0 V
    0xdb, 0x20,                                         // VCOM deselect level
    0xa4,                                               // display follows RAM
    DT_PROP(OLED_NODE, inversion_on) ? 0xa7 : 0xa6,     // normal / inverted
    0x81, SSD1306_CONTRAST,                             // contrast
    0xaf,                                               // display on
};

// Returns true if the OLED is answering and reports its display is off,
// which only happens after a full controller reset.
static bool oled_was_reset(void)
{
    uint8_t status;

    note_platform_i2c_lock();
    int err = i2c_read_dt(&oled_i2c, &status, sizeof(status));
    note_platform_i2c_unlock();

    if (err != 0) {
        LOG_WRN("OLED status read failed: %d", err);
        return false;
    }
    LOG_DBG("OLED status 0x%02x", status);
    return (status & SSD1306_STATUS_DISPLAY_OFF) != 0;
}

static void oled_reconfigure(void)
{
    note_platform_i2c_lock();
    int err = i2c_write_dt(&oled_i2c, ssd1306_config_cmds, sizeof(ssd1306_config_cmds));
    note_platform_i2c_unlock();

    if (err != 0) {
        LOG_WRN("OLED reconfigure failed: %d", err);
    }
}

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
    // Bit 6 should read 0 (display on) now that the driver has set it up.
    uint8_t status = 0;
    note_platform_i2c_lock();
    err = i2c_read_dt(&oled_i2c, &status, sizeof(status));
    note_platform_i2c_unlock();
    LOG_INF("OLED: ready (status 0x%02x, read %d)", status, err);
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

    if (oled_was_reset()) {
        LOG_WRN("OLED controller had reset (power glitch?); reconfiguring");
    }
    oled_reconfigure();

    // The flush rewrites the whole screen, so a reconfigured OLED shows the
    // current state straight away.
    note_platform_i2c_lock();
    int err = cfb_framebuffer_finalize(oled);
    note_platform_i2c_unlock();
    if (err != 0) {
        LOG_WRN("OLED update failed: %d", err);
    }
}
