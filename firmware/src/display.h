/*
 * display - the Letter Know OLED (SSD1306, 128x64).
 */

#ifndef DISPLAY_H
#define DISPLAY_H

#include <stdbool.h>
#include <stdint.h>

struct display_state {
    bool mail;            // mail waiting?
    bool have_distance;
    int32_t distance_mm;
    bool have_env;
    float temp_c;
    float humidity;
};

// Set up the display. Returns false if the OLED is missing; later calls to
// display_show() then do nothing.
bool display_init(void);

// Draw the current mailbox state.
void display_show(const struct display_state *s);

#endif
