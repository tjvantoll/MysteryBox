/***************************************************************************
  notecard - Notecard functionality for Letter Know

  This file encapsulates all Notecard functionality for Letter Know.
  It is specific to this project and is NOT A GENERAL PURPOSE LIBRARY.
***************************************************************************/

#ifndef NOTECARD_H
#define NOTECARD_H

#include <stdbool.h>
#include <stdint.h>

// A change at the mailbox: mail delivered, mail collected, or the door
// opened without the contents changing. Sent to mail.qo.
struct mail_event {
    const char *event;   // "delivery", "collected" or "opened"
    bool mail;           // mail in the box after the event
    int16_t distance_mm; // time-of-flight distance after the event
    int16_t empty_mm;    // distance that means "empty box"
    bool door;           // true when the accelerometer saw the door move
};

// A periodic reading of the conditions inside the box. Sent to conditions.qo.
struct conditions_report {
    float temp_c;
    float humidity;
    bool mail;
    int16_t distance_mm;
    bool hot;
    bool damp;
};

// Tunables, overridable from Notehub environment variables. A value of 0
// for empty_mm means "calibrate from the first reading after boot".
struct settings {
    int32_t empty_mm;     // env: empty_mm
    int32_t mail_mm;      // env: mail_mm     (how much closer = mail)
    int32_t motion_mg;    // env: motion_mg   (door-motion threshold, milli-g)
    int32_t report_mins;  // env: report_mins (conditions.qo interval)
    float hot_c;          // env: hot_c
    float damp_rh;        // env: damp_rh
};

// Configure the Notecard (hub.set) and the Notefile templates. Returns true
// once the Notecard has confirmed every request; retry until it does.
bool notecard_configure(void);

// Queue a mail event and sync it right away, so the owner hears about it
// promptly. Returns false if the Notecard rejected it.
bool notecard_send_mail_event(const struct mail_event *evt);

// Queue a conditions reading. With urgent set, sync it right away (used
// when a hot or damp alert starts).
bool notecard_send_conditions(const struct conditions_report *rpt, bool urgent);

// Apply any Notehub environment variable overrides to *s. Only talks to the
// Notecard's local copy of the environment, so it is cheap to call often.
// Returns true if any value in *s changed.
bool notecard_update_settings(struct settings *s);

#endif
