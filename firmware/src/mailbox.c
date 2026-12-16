/*
 * mailbox - Letter Know's mail detection state machine.
 */

#include "mailbox.h"

#include <math.h>

#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>

#include "display.h"
#include "notecard.h"
#include "sensors.h"

LOG_MODULE_REGISTER(mailbox, LOG_LEVEL_INF);

// The box must be still this long before a door session ends and the
// distance is measured (door shut, hand out of the box).
#define SETTLE_MS (5 * MSEC_PER_SEC)
// Give up on a session that never settles (for example, the box was moved
// and now rests at a new angle) and take the new angle as "at rest".
#define MAX_SESSION_MS (3 * 60 * MSEC_PER_SEC)
// How often the distance is checked outside a door session.
#define TOF_CHECK_MS (15 * MSEC_PER_SEC)
// A backstop change must be seen on this many checks in a row.
#define BACKSTOP_CONFIRMATIONS 2
// How often the Notecard's copy of the environment variables is checked.
#define SETTINGS_CHECK_MS (60 * MSEC_PER_SEC)
// The first conditions report goes out shortly after boot.
#define FIRST_REPORT_MS (20 * MSEC_PER_SEC)
// An automatic "empty box" baseline shorter than this means something is
// sitting on the sensor, not that the box floor is that close: with it, no
// mail could ever be detected. Wait for a clear reading instead.
#define MIN_CALIBRATION_MM 40
// Alerts clear only once the reading falls this far below the threshold,
// so a value hovering at the threshold doesn't send alert after alert.
#define HOT_HYSTERESIS_C   2.0f
#define DAMP_HYSTERESIS_RH 5.0f
// The resting acceleration vector follows slow changes (temperature drift)
// with this weight per step: 1/32 at 10 Hz is a ~3 s time constant.
#define REST_FILTER_SHIFT 5

static struct settings cfg = {
    .empty_mm = 0, // 0: calibrate from the first reading after boot
    .mail_mm = 10,
    .motion_mg = 100,
    .report_mins = 15,
    .hot_c = 40.0f,
    .damp_rh = 85.0f,
};

// Distance that means "empty box": cfg.empty_mm, or the boot calibration.
static int32_t empty_mm;
static bool mail;
// Distance when the mail state was last decided, so a second delivery on
// top of waiting mail can be told apart from the door just being opened.
static int32_t mail_distance_mm;
static int backstop_count;

static bool in_session;
static int64_t session_start;
static int64_t last_motion;
static int32_t rest_mg[3];
static bool rest_valid;

static bool alert_hot;
static bool alert_damp;

static int64_t next_tof_check;
static int64_t next_report;
static int64_t next_settings_check;

static struct display_state screen;

static bool has_mail(int32_t distance_mm)
{
    return empty_mm > 0 && distance_mm < empty_mm - cfg.mail_mm;
}

static void redraw(void)
{
    screen.mail = mail;
    display_show(&screen);
}

static bool measure_distance(int32_t *mm)
{
    int err = sensors_read_distance_mm(mm);
    screen.have_distance = (err == 0);
    if (err == 0) {
        screen.distance_mm = *mm;
    }
    return err == 0;
}

static void calibrate_if_needed(int32_t distance_mm)
{
    if (cfg.empty_mm > 0) {
        empty_mm = cfg.empty_mm;
    } else if (empty_mm == 0) {
        if (distance_mm < MIN_CALIBRATION_MM) {
            LOG_WRN("not calibrating: %d mm is too close (something on the sensor?)",
                    distance_mm);
            return;
        }
        empty_mm = distance_mm;
        LOG_INF("calibrated empty box at %d mm (set env var empty_mm to pin it)",
                empty_mm);
    }
}

static void send_event(const char *event, int32_t distance_mm, bool door)
{
    struct mail_event evt = {
        .event = event,
        .mail = mail,
        .distance_mm = (int16_t)distance_mm,
        .empty_mm = (int16_t)empty_mm,
        .door = door,
    };

    LOG_INF("EVENT %s: mail=%d distance=%d mm empty=%d mm door=%d",
            event, mail, distance_mm, empty_mm, door);
    if (!notecard_send_mail_event(&evt)) {
        LOG_ERR("mail event not queued");
    }
}

// Decide what a door session (or a confirmed backstop change) meant.
static void evaluate(bool door)
{
    int32_t d;

    if (!measure_distance(&d)) {
        LOG_WRN("door session ended but distance unavailable");
        return;
    }
    calibrate_if_needed(d);

    bool now_mail = has_mail(d);
    const char *event;

    if (!mail && now_mail) {
        event = "delivery";
    } else if (mail && !now_mail) {
        event = "collected";
    } else if (mail && now_mail && d < mail_distance_mm - cfg.mail_mm) {
        event = "delivery"; // more mail on top of mail already waiting
    } else if (door) {
        event = "opened";
    } else {
        return;
    }

    mail = now_mail;
    mail_distance_mm = d;
    backstop_count = 0;
    send_event(event, d, door);
    redraw();
}

static void check_door(int64_t now)
{
    int32_t a[3];

    if (sensors_read_accel_mg(a) != 0) {
        return;
    }
    if (!rest_valid) {
        for (int i = 0; i < 3; i++) {
            rest_mg[i] = a[i];
        }
        rest_valid = true;
        return;
    }

    float sq = 0.0f;
    for (int i = 0; i < 3; i++) {
        float diff = (float)(a[i] - rest_mg[i]);
        sq += diff * diff;
    }
    bool moving = sqrtf(sq) > (float)cfg.motion_mg;

    if (moving) {
        last_motion = now;
        if (!in_session) {
            in_session = true;
            session_start = now;
            LOG_INF("door motion (%.0f mg)", (double)sqrtf(sq));
        }
        return;
    }

    if (!in_session) {
        // Track slow drift only while nothing is happening.
        for (int i = 0; i < 3; i++) {
            rest_mg[i] += (a[i] - rest_mg[i]) >> REST_FILTER_SHIFT;
        }
        return;
    }

    if (now - last_motion >= SETTLE_MS) {
        in_session = false;
        LOG_INF("door settled after %lld ms", now - session_start);
        evaluate(true);
    }
}

static void end_stuck_session(int64_t now)
{
    if (in_session && now - session_start >= MAX_SESSION_MS) {
        LOG_WRN("door session never settled; taking the current angle as rest");
        in_session = false;
        rest_valid = false;
        evaluate(true);
    }
}

// Report the conditions inside the box. Urgent reports (a new hot or damp
// alert) sync right away; routine ones wait for the outbound interval.
static void report_conditions(bool urgent)
{
    if (!screen.have_env) {
        LOG_WRN("no temperature/humidity reading; skipping conditions report");
        return;
    }
    struct conditions_report rpt = {
        .temp_c = screen.temp_c,
        .humidity = screen.humidity,
        .mail = mail,
        .distance_mm = (int16_t)(screen.have_distance ? screen.distance_mm : 0),
        .hot = alert_hot,
        .damp = alert_damp,
    };

    LOG_INF("conditions: %.1f C, %.0f %%RH, mail=%d%s%s%s", (double)rpt.temp_c,
            (double)rpt.humidity, rpt.mail, rpt.hot ? ", HOT" : "",
            rpt.damp ? ", DAMP" : "", urgent ? " (urgent)" : "");
    if (!notecard_send_conditions(&rpt, urgent)) {
        LOG_ERR("conditions not queued");
    }
}

static void read_conditions(void)
{
    float t, rh;

    screen.have_env = (sensors_read_env(&t, &rh) == 0);
    if (!screen.have_env) {
        return;
    }
    screen.temp_c = t;
    screen.humidity = rh;

    bool was_hot = alert_hot;
    bool was_damp = alert_damp;

    alert_hot = alert_hot ? (t > cfg.hot_c - HOT_HYSTERESIS_C) : (t >= cfg.hot_c);
    alert_damp = alert_damp ? (rh > cfg.damp_rh - DAMP_HYSTERESIS_RH) : (rh >= cfg.damp_rh);

    if ((alert_hot && !was_hot) || (alert_damp && !was_damp)) {
        report_conditions(true);
    }
}

// Outside a door session: refresh the screen, and catch mail-state changes
// the accelerometer missed.
static void backstop_check(void)
{
    int32_t d;

    read_conditions();
    if (!measure_distance(&d)) {
        redraw();
        return;
    }
    calibrate_if_needed(d);
    LOG_INF("distance %d mm (empty %d, mail below %d)", d, empty_mm, empty_mm - cfg.mail_mm);

    if (has_mail(d) != mail) {
        backstop_count++;
        LOG_INF("mail state looks %s (%d/%d)", has_mail(d) ? "full" : "empty",
                backstop_count, BACKSTOP_CONFIRMATIONS);
        if (backstop_count >= BACKSTOP_CONFIRMATIONS) {
            evaluate(false);
            return;
        }
    } else {
        backstop_count = 0;
        if (mail && d < mail_distance_mm) {
            // Track the pile settling so a later delivery is measured
            // against what is really in the box now.
            mail_distance_mm = d;
        }
    }
    redraw();
}

static void apply_settings(void)
{
    if (!notecard_update_settings(&cfg)) {
        return;
    }
    if (cfg.empty_mm > 0) {
        empty_mm = cfg.empty_mm;
    }
    // A new calibration or threshold is not an event: quietly re-decide.
    if (screen.have_distance) {
        mail = has_mail(screen.distance_mm);
        mail_distance_mm = screen.distance_mm;
    }
    next_report = k_uptime_get() + (int64_t)cfg.report_mins * 60 * MSEC_PER_SEC;
    redraw();
}

void mailbox_init(void)
{
    sensors_init();
    display_init();

    apply_settings();
    read_conditions();

    int32_t d;
    if (measure_distance(&d)) {
        calibrate_if_needed(d);
        mail = has_mail(d);
        mail_distance_mm = d;
        LOG_INF("start: distance %d mm, empty %d mm, mail=%d", d, empty_mm, mail);
    } else {
        LOG_WRN("start: no distance reading; mail detection waits for one");
    }
    if (!sensors_have_accel()) {
        LOG_WRN("no accelerometer: detecting mail by distance alone");
    }
    redraw();

    int64_t now = k_uptime_get();
    next_tof_check = now + TOF_CHECK_MS;
    next_report = now + FIRST_REPORT_MS;
    next_settings_check = now + SETTINGS_CHECK_MS;
}

void mailbox_step(void)
{
    int64_t now = k_uptime_get();

    if (sensors_have_accel()) {
        check_door(now);
        end_stuck_session(now);
    }

    if (in_session) {
        return; // the door is moving; measure once it settles
    }

    if (now >= next_tof_check) {
        next_tof_check = now + TOF_CHECK_MS;
        backstop_check();
    }

    if (now >= next_report) {
        next_report = now + (int64_t)cfg.report_mins * 60 * MSEC_PER_SEC;
        report_conditions(false);
    }

    if (now >= next_settings_check) {
        next_settings_check = now + SETTINGS_CHECK_MS;
        apply_settings();
    }
}
