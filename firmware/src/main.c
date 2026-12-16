/*
 * Letter Know - the smart mailbox that lets you know when the mail's in.
 *
 * Notecarrier CX (Cygnet STM32L433 host) + Notecard, with a VL53L1X
 * time-of-flight sensor, LIS3DH accelerometer, SHT40 temperature/humidity
 * sensor and SSD1306 OLED on the Qwiic bus.
 */

#include <zephyr/device.h>
#include <zephyr/drivers/watchdog.h>
#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>

#include "mailbox.h"
#include "notecard.h"

LOG_MODULE_REGISTER(app, LOG_LEVEL_INF);

// Reset the host if the main loop stalls for this long.
#define WATCHDOG_TIMEOUT_MS (30 * MSEC_PER_SEC)

static const struct device *const wdt = DEVICE_DT_GET(DT_ALIAS(watchdog0));
static int wdt_channel = -1;

static void watchdog_start(void)
{
    if (!device_is_ready(wdt)) {
        LOG_WRN("watchdog not ready");
        return;
    }
    struct wdt_timeout_cfg cfg = {
        .window = { .min = 0, .max = WATCHDOG_TIMEOUT_MS },
        .flags = WDT_FLAG_RESET_SOC,
    };
    wdt_channel = wdt_install_timeout(wdt, &cfg);
    if (wdt_channel < 0) {
        LOG_ERR("watchdog timeout not installed: %d", wdt_channel);
        return;
    }
    int err = wdt_setup(wdt, WDT_OPT_PAUSE_HALTED_BY_DBG);
    if (err != 0) {
        LOG_ERR("watchdog not started: %d", err);
        wdt_channel = -1;
    }
}

static void watchdog_feed(void)
{
    if (wdt_channel >= 0) {
        wdt_feed(wdt, wdt_channel);
    }
}

int main(void)
{
    LOG_INF("Letter Know starting");
    watchdog_start();

    // The first request after boot can fail with an {io} error while the
    // Notecard interface resets, so retry with a new request until the
    // Notecard confirms the configuration.
    while (!notecard_configure()) {
        LOG_WRN("Notecard not configured, retrying");
        watchdog_feed();
        k_sleep(K_SECONDS(1));
    }
    LOG_INF("Notecard configured");

    mailbox_init();

    while (1) {
        mailbox_step();
        watchdog_feed();
        k_sleep(K_MSEC(MAILBOX_STEP_MS));
    }

    return 0;
}
