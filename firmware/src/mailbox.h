/*
 * mailbox - Letter Know's mail detection state machine.
 *
 * Door sessions: the accelerometer is polled at ~10 Hz. Motion beyond
 * motion_mg starts a session; when the box has been still for a few seconds
 * the session ends and the time-of-flight distance decides what happened:
 * a delivery, a collection, or just an opened door.
 *
 * Backstop: every few seconds outside a session the distance is checked
 * anyway, so a change the accelerometer missed (or a box with no
 * accelerometer) is still reported, once it has been seen twice in a row.
 */

#ifndef MAILBOX_H
#define MAILBOX_H

// Read the sensors, calibrate the empty box, and draw the first screen.
void mailbox_init(void);

// Do one pass of the state machine. Call every MAILBOX_STEP_MS.
void mailbox_step(void);

#define MAILBOX_STEP_MS 100

#endif
