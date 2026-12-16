/***************************************************************************
  notecard - Notecard functionality for Letter Know

  This file encapsulates all Notecard functionality for Letter Know.
  It is specific to this project and is NOT A GENERAL PURPOSE LIBRARY.
***************************************************************************/

#include "notecard.h"

#include <stdlib.h>
#include <string.h>

#include <zephyr/logging/log.h>
#include <note.h>

LOG_MODULE_REGISTER(notecard, LOG_LEVEL_INF);

#define MAIL_NOTEFILE       "mail.qo"
#define CONDITIONS_NOTEFILE "conditions.qo"

// Seconds-since-epoch of the last environment change we applied, from the
// env.get "time" field. 0 means "never read".
static int64_t env_time;

static bool configure_hub(void)
{
    J *req = NoteNewRequest("hub.set");
    if (req == NULL) {
        return false;
    }
    JAddStringToObject(req, "product", CONFIG_BLUES_NOTEHUB_PRODUCT_UID);
    // Continuous mode while developing on USB power: lowest latency and easy
    // to watch in Notehub. For a battery-powered mailbox, switch to
    // "periodic" with "voutbound"/"vinbound" (mail events still sync
    // immediately because they are added with "sync": true).
    JAddStringToObject(req, "mode", "continuous");
    JAddNumberToObject(req, "duration", 15); // new session every 15 minutes
    JAddNumberToObject(req, "outbound", 15); // upload conditions.qo every 15 min
    JAddNumberToObject(req, "inbound", 60);  // pick up env var changes hourly
    return NoteRequest(req);
}

static bool define_mail_template(void)
{
    J *req = NoteNewRequest("note.template");
    if (req == NULL) {
        return false;
    }
    JAddStringToObject(req, "file", MAIL_NOTEFILE);
    J *body = JAddObjectToObject(req, "body");
    if (body == NULL) {
        JDelete(req); // sending without a body would clear the template
        return false;
    }
    JAddStringToObject(body, "event", TSTRINGV);
    JAddBoolToObject(body, "mail", TBOOL);
    JAddNumberToObject(body, "distance_mm", TINT16);
    JAddNumberToObject(body, "empty_mm", TINT16);
    JAddBoolToObject(body, "door", TBOOL);
    return NoteRequest(req);
}

static bool define_conditions_template(void)
{
    J *req = NoteNewRequest("note.template");
    if (req == NULL) {
        return false;
    }
    JAddStringToObject(req, "file", CONDITIONS_NOTEFILE);
    J *body = JAddObjectToObject(req, "body");
    if (body == NULL) {
        JDelete(req);
        return false;
    }
    JAddNumberToObject(body, "temp", TFLOAT32);
    JAddNumberToObject(body, "humidity", TFLOAT32);
    JAddBoolToObject(body, "mail", TBOOL);
    JAddNumberToObject(body, "distance_mm", TINT16);
    JAddBoolToObject(body, "hot", TBOOL);
    JAddBoolToObject(body, "damp", TBOOL);
    return NoteRequest(req);
}

bool notecard_configure(void)
{
    // Sending an identical template again is safe; the Notecard skips it.
    return configure_hub() && define_mail_template() && define_conditions_template();
}

// Send a note.add and log the Notecard's reason if it is rejected (for
// example, a template mismatch).
static bool send_note(J *req)
{
    J *rsp = NoteRequestResponse(req);
    bool ok = !NoteResponseError(rsp);
    if (!ok) {
        LOG_ERR("note.add failed: %s", rsp ? JGetString(rsp, "err") : "no response");
    }
    NoteDeleteResponse(rsp);
    return ok;
}

bool notecard_send_mail_event(const struct mail_event *evt)
{
    J *req = NoteNewRequest("note.add");
    if (req == NULL) {
        return false;
    }
    JAddStringToObject(req, "file", MAIL_NOTEFILE);
    // Mail events are rare and are the whole point of the product: upload
    // each one immediately instead of waiting for the outbound interval.
    JAddBoolToObject(req, "sync", true);
    // Templates drop false/0 fields by default ("omitempty"). "mail": false
    // after a collection is meaningful, so keep every field.
    JAddBoolToObject(req, "full", true);
    J *body = JAddObjectToObject(req, "body");
    if (body == NULL) {
        JDelete(req);
        return false;
    }
    JAddStringToObject(body, "event", evt->event);
    JAddBoolToObject(body, "mail", evt->mail);
    JAddNumberToObject(body, "distance_mm", evt->distance_mm);
    JAddNumberToObject(body, "empty_mm", evt->empty_mm);
    JAddBoolToObject(body, "door", evt->door);
    return send_note(req);
}

bool notecard_send_conditions(const struct conditions_report *rpt, bool urgent)
{
    J *req = NoteNewRequest("note.add");
    if (req == NULL) {
        return false;
    }
    JAddStringToObject(req, "file", CONDITIONS_NOTEFILE);
    if (urgent) {
        JAddBoolToObject(req, "sync", true);
    }
    JAddBoolToObject(req, "full", true);
    J *body = JAddObjectToObject(req, "body");
    if (body == NULL) {
        JDelete(req);
        return false;
    }
    JAddNumberToObject(body, "temp", rpt->temp_c);
    JAddNumberToObject(body, "humidity", rpt->humidity);
    JAddBoolToObject(body, "mail", rpt->mail);
    JAddNumberToObject(body, "distance_mm", rpt->distance_mm);
    JAddBoolToObject(body, "hot", rpt->hot);
    JAddBoolToObject(body, "damp", rpt->damp);
    return send_note(req);
}

// Environment variables arrive as strings. Apply one if it is set and
// parses to a positive number. Returns true if the setting changed.
static bool apply_int(J *body, const char *name, int32_t *value)
{
    const char *str = JGetString(body, name);
    if (str[0] == '\0') {
        return false;
    }
    long v = strtol(str, NULL, 10);
    if (v <= 0 || v == *value) {
        return false;
    }
    LOG_INF("env %s = %ld (was %d)", name, v, *value);
    *value = (int32_t)v;
    return true;
}

static bool apply_float(J *body, const char *name, float *value)
{
    const char *str = JGetString(body, name);
    if (str[0] == '\0') {
        return false;
    }
    float v = strtof(str, NULL);
    if (v <= 0.0f || v == *value) {
        return false;
    }
    LOG_INF("env %s = %.1f (was %.1f)", name, (double)v, (double)*value);
    *value = v;
    return true;
}

bool notecard_update_settings(struct settings *s)
{
    J *req = NoteNewRequest("env.get");
    if (req == NULL) {
        return false;
    }
    J *names = JAddArrayToObject(req, "names");
    if (names == NULL) {
        JDelete(req);
        return false;
    }
    JAddItemToArray(names, JCreateString("empty_mm"));
    JAddItemToArray(names, JCreateString("mail_mm"));
    JAddItemToArray(names, JCreateString("motion_mg"));
    JAddItemToArray(names, JCreateString("report_mins"));
    JAddItemToArray(names, JCreateString("hot_c"));
    JAddItemToArray(names, JCreateString("damp_rh"));
    if (env_time != 0) {
        // Only return variables if something changed since the last read;
        // otherwise the Notecard answers {env-not-modified}.
        JAddNumberToObject(req, "time", (JNUMBER)env_time);
    }

    J *rsp = NoteRequestResponse(req);
    if (rsp == NULL) {
        return false;
    }
    if (NoteResponseError(rsp)) {
        if (!NoteResponseErrorContains(rsp, "{env-not-modified}")) {
            LOG_WRN("env.get failed: %s", JGetString(rsp, "err"));
        }
        NoteDeleteResponse(rsp);
        return false;
    }

    bool changed = false;
    J *body = JGetObject(rsp, "body");
    if (body != NULL) {
        changed |= apply_int(body, "empty_mm", &s->empty_mm);
        changed |= apply_int(body, "mail_mm", &s->mail_mm);
        changed |= apply_int(body, "motion_mg", &s->motion_mg);
        changed |= apply_int(body, "report_mins", &s->report_mins);
        changed |= apply_float(body, "hot_c", &s->hot_c);
        changed |= apply_float(body, "damp_rh", &s->damp_rh);
    }
    env_time = JGetInt(rsp, "time");
    NoteDeleteResponse(rsp);
    return changed;
}
