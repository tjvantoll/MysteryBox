/*
 * sensors - the Letter Know sensors on the shared Qwiic / I2C1 bus.
 */

#include "sensors.h"

#include <stdlib.h>

#include <zephyr/device.h>
#include <zephyr/drivers/sensor.h>
#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>

// note-zephyr's I2C lock: the Notecard shares this bus, so every sensor
// transfer is wrapped in the same lock note-c takes for its exchanges.
#include "hooks/hooks.h"

LOG_MODULE_REGISTER(sensors, LOG_LEVEL_INF);

// Number of time-of-flight readings to take the median of.
#define TOF_SAMPLES 5
// Readings outside this window are treated as invalid (no target, or the
// sensor reporting an error as 0).
#define TOF_MIN_VALID_MM 10
#define TOF_MAX_VALID_MM 2000
// VL53L1_DISTANCEMODE_SHORT: up to ~1.3 m, better immunity to ambient light.
// A mailbox is far shorter than that.
#define TOF_DISTANCE_MODE_SHORT 1

static const struct device *const tof = DEVICE_DT_GET(DT_ALIAS(tof));
static const struct device *const accel = DEVICE_DT_GET(DT_ALIAS(accel));
static const struct device *const env = DEVICE_DT_GET(DT_ALIAS(env_sensor));

static bool have_tof;
static bool have_accel;
static bool have_env;

void sensors_init(void)
{
    have_tof = device_is_ready(tof);
    have_accel = device_is_ready(accel);
    have_env = device_is_ready(env);

    LOG_INF("VL53L1X time-of-flight: %s", have_tof ? "ready" : "NOT FOUND");
    LOG_INF("LIS3DH accelerometer:   %s", have_accel ? "ready" : "NOT FOUND");
    LOG_INF("SHT40 temp/humidity:    %s", have_env ? "ready" : "NOT FOUND");

    if (have_accel) {
        int32_t a[3];
        if (sensors_read_accel_mg(a) == 0) {
            LOG_INF("LIS3DH at rest: x=%d y=%d z=%d mg", a[0], a[1], a[2]);
        }
    }

    if (have_tof) {
        struct sensor_value mode = { .val1 = TOF_DISTANCE_MODE_SHORT };
        note_platform_i2c_lock();
        int err = sensor_attr_set(tof, SENSOR_CHAN_DISTANCE, SENSOR_ATTR_CONFIGURATION, &mode);
        note_platform_i2c_unlock();
        if (err != 0) {
            LOG_WRN("VL53L1X short distance mode not set: %d", err);
        }
    }
}

bool sensors_have_tof(void)
{
    return have_tof;
}

bool sensors_have_accel(void)
{
    return have_accel;
}

bool sensors_have_env(void)
{
    return have_env;
}

static int read_tof_once(int32_t *mm)
{
    struct sensor_value val;

    note_platform_i2c_lock();
    int err = sensor_sample_fetch(tof);
    if (err == 0) {
        // The driver waits for the measurement inside channel_get, and
        // reports whole millimetres in val1.
        err = sensor_channel_get(tof, SENSOR_CHAN_DISTANCE, &val);
    }
    note_platform_i2c_unlock();

    if (err != 0) {
        return err;
    }
    if (val.val1 < TOF_MIN_VALID_MM || val.val1 > TOF_MAX_VALID_MM) {
        return -ERANGE;
    }
    *mm = val.val1;
    return 0;
}

static int cmp_i32(const void *a, const void *b)
{
    int32_t x = *(const int32_t *)a;
    int32_t y = *(const int32_t *)b;

    return (x > y) - (x < y);
}

int sensors_read_distance_mm(int32_t *mm)
{
    if (!have_tof) {
        return -ENODEV;
    }

    int32_t samples[TOF_SAMPLES];
    int n = 0;
    int last_err = 0;

    for (int i = 0; i < TOF_SAMPLES; i++) {
        int err = read_tof_once(&samples[n]);
        if (err == 0) {
            n++;
        } else {
            last_err = err;
        }
    }
    if (n == 0) {
        LOG_WRN("no valid distance readings (%d)", last_err);
        return last_err;
    }

    qsort(samples, n, sizeof(samples[0]), cmp_i32);
    *mm = samples[n / 2];
    LOG_DBG("distance samples: n=%d min=%d median=%d max=%d", n, samples[0], *mm,
            samples[n - 1]);
    return 0;
}

int sensors_read_accel_mg(int32_t xyz[3])
{
    if (!have_accel) {
        return -ENODEV;
    }

    struct sensor_value val[3];

    note_platform_i2c_lock();
    int err = sensor_sample_fetch(accel);
    if (err == 0) {
        err = sensor_channel_get(accel, SENSOR_CHAN_ACCEL_XYZ, val);
    }
    note_platform_i2c_unlock();

    if (err != 0) {
        return err;
    }
    for (int i = 0; i < 3; i++) {
        // m/s^2 -> milli-g
        xyz[i] = (int32_t)(sensor_value_to_double(&val[i]) * 1000.0 / SENSOR_G * 1000000.0);
    }
    return 0;
}

int sensors_read_env(float *temp_c, float *humidity)
{
    if (!have_env) {
        return -ENODEV;
    }

    struct sensor_value t, rh;

    note_platform_i2c_lock();
    int err = sensor_sample_fetch(env);
    if (err == 0) {
        err = sensor_channel_get(env, SENSOR_CHAN_AMBIENT_TEMP, &t);
    }
    if (err == 0) {
        err = sensor_channel_get(env, SENSOR_CHAN_HUMIDITY, &rh);
    }
    note_platform_i2c_unlock();

    if (err != 0) {
        LOG_WRN("SHT40 read failed: %d", err);
        return err;
    }
    *temp_c = (float)sensor_value_to_double(&t);
    *humidity = (float)sensor_value_to_double(&rh);
    return 0;
}
