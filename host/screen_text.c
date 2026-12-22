/* What each screen says, as a line of JSON before its frame hash: linked into
 * origo-screens with the linker's --wrap, so the app calls these in place of
 * the renderer's functions and each passes the call on. The app and the
 * renderer are the ones origo-replay runs, with nothing added to either.
 *
 * tests/replay_flows.py reads the lines. They hold the text the app asked for
 * and where the cursor is, not how it was drawn, which tests/test_render.c
 * checks. */
#include "seedtool_display.h"
#include "seedtool_render.h"

#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* The screen drawn but not shown yet. A renderer function may call another, and
 * a QR that does not fit draws nothing, so only the last word before the flush
 * is printed. */
static char line[8192];
static size_t used;

static void put(const char* format, ...) __attribute__((format(printf, 1, 2)));
static void put(const char* format, ...)
{
    va_list args;
    va_start(args, format);
    const int written = vsnprintf(line + used, sizeof(line) - used, format, args);
    va_end(args);
    if (written < 0 || (size_t)written >= sizeof(line) - used) {
        fputs("screen_text: a screen does not fit its line\n", stderr);
        exit(EXIT_FAILURE);
    }
    used += (size_t)written;
}

static void put_string(const char* text)
{
    if (!text) {
        put("null");
        return;
    }
    put("\"");
    for (; *text; ++text) {
        const unsigned char c = (unsigned char)*text;
        if (c < ' ' || c == '"' || c == '\\' || c > '~') {
            put("\\u%04x", c);
        } else {
            put("%c", c);
        }
    }
    put("\"");
}

static void put_field(const char* name, const char* text)
{
    put(",\"%s\":", name);
    put_string(text);
}

static void put_strings(const char* name, const char* const* text, const size_t count)
{
    put(",\"%s\":[", name);
    for (size_t i = 0; i < count; ++i) {
        put("%s", i ? "," : "");
        put_string(text[i]);
    }
    put("]");
}

static void begin(const char* kind, const char* title)
{
    used = 0;
    put("{\"kind\":\"%s\"", kind);
    put_field("title", title);
}

static void put_selected(const size_t selected)
{
    if (selected == SEEDTOOL_NAV_BACK) {
        put_field("selected", "back");
    } else if (selected == SEEDTOOL_NAV_CONFIRM) {
        put_field("selected", "confirm");
    } else if (selected == SEEDTOOL_NAV_BODY) {
        put_field("selected", "body");
    } else if (selected == SEEDTOOL_NAV_SHADE) {
        put_field("selected", "shade");
    } else {
        put(",\"selected\":%zu", selected);
    }
}

static void put_nav(const seedtool_nav_t* nav)
{
    put_selected(nav->selected);
    put_field("confirm", nav->confirm == SEEDTOOL_CONFIRM_NONE ? NULL
            : !nav->confirm_enabled                            ? "dim"
            : nav->confirm == SEEDTOOL_CONFIRM_TICK            ? "tick"
                                                               : "forward");
    put(",\"back\":%s", nav->back ? "true" : "false");
    put_field("counter", nav->counter);
    put_field("fingerprint", nav->fingerprint);
}

static void put_tally(const seedtool_tally_t* tally)
{
    if (tally) {
        put(",\"tally\":[%u,%u]", tally->done, tally->total);
    }
}

/* Declares the renderer's own function and its replacement. */
#define WRAP(type, name, ...)            \
    type __real_##name(__VA_ARGS__);     \
    type __wrap_##name(__VA_ARGS__);     \
    type __wrap_##name(__VA_ARGS__)

WRAP(void, seedtool_display_flush, void)
{
    if (used) {
        printf("screen %s}\n", line);
        used = 0;
    }
    __real_seedtool_display_flush();
}

WRAP(void, seedtool_render_splash, void)
{
    __real_seedtool_render_splash();
    begin("splash", NULL);
}

WRAP(void, seedtool_render_screen, const char* title, const char* line1, const char* line2, const char* footer)
{
    __real_seedtool_render_screen(title, line1, line2, footer);
    begin("message", title);
    put_strings("lines", (const char* const[]) { line1, line2, footer }, 3);
}

WRAP(void, seedtool_render_tally_screen, const char* title, const char* line1, const char* line2, const char* footer,
    const seedtool_tally_t* tally)
{
    __real_seedtool_render_tally_screen(title, line1, line2, footer, tally);
    begin("tally", title);
    put_strings("lines", (const char* const[]) { line1, line2, footer }, 3);
    put_tally(tally);
}

WRAP(void, seedtool_render_nav_text, const seedtool_nav_t* nav, const char* title, const char* line1,
    const char* line2, const char* line3)
{
    __real_seedtool_render_nav_text(nav, title, line1, line2, line3);
    begin("text", title);
    put_strings("lines", (const char* const[]) { line1, line2, line3 }, 3);
    put_nav(nav);
}

WRAP(void, seedtool_render_nav_grouped, const seedtool_nav_t* nav, const char* title, const char* const* lines,
    const size_t* first_group, size_t count)
{
    __real_seedtool_render_nav_grouped(nav, title, lines, first_group, count);
    begin("text", title);
    put_strings("lines", lines, count);
    put_nav(nav);
}

WRAP(void, seedtool_render_nav_rows, const seedtool_nav_t* nav, const char* title, const char* const* rows,
    size_t count)
{
    __real_seedtool_render_nav_rows(nav, title, rows, count);
    begin("text", title);
    put_strings("lines", rows, count);
    put_nav(nav);
}

WRAP(void, seedtool_render_nav_list, const seedtool_nav_t* nav, const char* title, const char* const* items,
    size_t count, size_t top)
{
    __real_seedtool_render_nav_list(nav, title, items, count, top);
    begin("list", title);
    put_strings("items", items, count);
    put(",\"top\":%zu", top);
    put_nav(nav);
}

WRAP(void, seedtool_render_digits, const char* title, const char* digits, size_t count, size_t active,
    const char* footer)
{
    __real_seedtool_render_digits(title, digits, count, active, footer);
    begin("digits", title);
    put_field("text", digits);
    put(",\"active\":%zu", active);
}

WRAP(void, seedtool_render_value_box, const char* title, const char* text, bool back, const char* footer,
    const seedtool_tally_t* tally)
{
    __real_seedtool_render_value_box(title, text, back, footer, tally);
    begin("value", title);
    put_field("text", back ? "\b" : text);
    put_tally(tally);
}

WRAP(void, seedtool_render_level, const char* title, unsigned level, unsigned max, const char* footer)
{
    __real_seedtool_render_level(title, level, max, footer);
    begin("level", title);
    put(",\"level\":[%u,%u]", level, max);
}

WRAP(void, seedtool_render_keyboard, const char* title, const char* text, const char* layout, const bool* enabled,
    size_t selected, size_t position, size_t total)
{
    __real_seedtool_render_keyboard(title, text, layout, enabled, selected, position, total);
    const size_t keys = seedtool_layout_keys(layout);
    begin("keyboard", title);
    put_field("text", text);
    put(",\"keys\":[");
    for (size_t i = 0; i < keys; ++i) {
        /* A key that cannot be reached is "", so its place still counts. */
        const char key[2] = { !enabled || enabled[i] ? seedtool_layout_key(layout, i) : '\0', '\0' };
        put("%s", i ? "," : "");
        put_string(key);
    }
    put("],\"selected\":%zu", selected);
}

static bool put_qr(const bool drawn, const char* title, const char* view, const size_t selected)
{
    if (drawn) {
        begin("qr", title);
        put_field("view", view);
        put_selected(selected);
    }
    return drawn;
}

static void put_hex(const uint8_t* data, const size_t len)
{
    put(",\"hex\":\"");
    for (size_t i = 0; i < len; ++i) {
        put("%02x", data[i]);
    }
    put("\"");
}

WRAP(bool, seedtool_render_qr, const char* title, const char* text, size_t selected)
{
    const bool drawn = put_qr(__real_seedtool_render_qr(title, text, selected), title, "code", selected);
    if (drawn) {
        put_field("text", text);
    }
    return drawn;
}

WRAP(bool, seedtool_render_qr_address, const char* title, const char* text, size_t selected)
{
    const bool drawn
        = put_qr(__real_seedtool_render_qr_address(title, text, selected), title, "code and address", selected);
    if (drawn) {
        put_field("text", text);
    }
    return drawn;
}

WRAP(bool, seedtool_render_qr_bytes, const char* title, const uint8_t* data, size_t len, size_t selected)
{
    const bool drawn = put_qr(__real_seedtool_render_qr_bytes(title, data, len, selected), title, "code", selected);
    if (drawn) {
        put_hex(data, len);
    }
    return drawn;
}

WRAP(bool, seedtool_render_qr_bytes_map, const char* title, const uint8_t* data, size_t len, size_t selected)
{
    const bool drawn = put_qr(__real_seedtool_render_qr_bytes_map(title, data, len, selected), title, "map", selected);
    if (drawn) {
        put_hex(data, len);
    }
    return drawn;
}

WRAP(bool, seedtool_render_qr_bytes_region, const char* title, const uint8_t* data, size_t len, size_t region_index,
    size_t selected)
{
    char view[32];
    (void)snprintf(view, sizeof(view), "region %zu", region_index + 1);
    const bool drawn = put_qr(
        __real_seedtool_render_qr_bytes_region(title, data, len, region_index, selected), title, view, selected);
    if (drawn) {
        put_hex(data, len);
    }
    return drawn;
}

static void put_stackbit(const seedtool_nav_t* nav, const char* title, const unsigned number, const char* word,
    const char* footer)
{
    char text[24];
    (void)snprintf(text, sizeof(text), "%04u", number);
    begin("text", title);
    put_strings("lines", (const char* const[]) { text, word, footer }, 3);
    put_nav(nav);
}

WRAP(void, seedtool_render_stackbit_screen, const seedtool_nav_t* nav, const char* title, unsigned word_number,
    const char* word, const char* footer)
{
    __real_seedtool_render_stackbit_screen(nav, title, word_number, word, footer);
    put_stackbit(nav, title, word_number, word, footer);
}

WRAP(void, seedtool_render_stackbit_physical_screen, const seedtool_nav_t* nav, const char* title,
    unsigned word_number, const char* word, const char* footer)
{
    __real_seedtool_render_stackbit_physical_screen(nav, title, word_number, word, footer);
    put_stackbit(nav, title, word_number, word, footer);
}
