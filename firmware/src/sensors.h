/*
 * sensors - the Letter Know sensors on the shared Qwiic / I2C1 bus.
 *
 * Every sensor is optional: a sensor that fails to probe at boot is reported
 * once and then skipped, so the rest of the mailbox keeps working.
 */

#ifndef SENSORS_H
#define SENSORS_H

#include <stdbool.h>
#include <stdint.h>

// Log which sensors are present. Call once at startup.
void sensors_init(void);

bool sensors_have_tof(void);
bool sensors_have_accel(void);
bool sensors_have_env(void);

// Distance from the time-of-flight sensor to whatever is below it, as the
// median of several readings. Returns 0 on success.
int sensors_read_distance_mm(int32_t *mm);

// Acceleration in milli-g on each axis. Returns 0 on success.
int sensors_read_accel_mg(int32_t xyz[3]);

// Temperature (deg C) and relative humidity (%). Returns 0 on success.
int sensors_read_env(float *temp_c, float *humidity);

#endif
