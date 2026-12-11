#include "../psum.h"
#include <string.h>

void battery_init(BatteryData *b) {
    ZeroMemory(b, sizeof(*b));
    b->id = -1;
    b->remaining_pct = -1;
    b->cycle_count = -1;
    b->design_wh = b->full_wh = b->remaining_wh = -1.0;
    b->voltage_v = b->power_w = b->temperature_c = -1.0;
    lstrcpyW(b->source, L"Unavailable");
}

static void copy_if_empty(wchar_t *dst, const wchar_t *src, int cap) {
    if (!dst[0] && src[0]) lstrcpynW(dst, src, cap);
}

void battery_merge(BatteryData *a, const BatteryData *b) {
    if (a->id < 0) a->id = b->id;
    if (b->remaining_pct >= 0) a->remaining_pct = b->remaining_pct;
    if (a->cycle_count < 0) a->cycle_count = b->cycle_count;
    if (a->design_wh < 0) a->design_wh = b->design_wh;
    if (a->full_wh < 0) a->full_wh = b->full_wh;
    if (b->remaining_wh >= 0) a->remaining_wh = b->remaining_wh;
    if (b->voltage_v >= 0) a->voltage_v = b->voltage_v;
    if (b->power_w >= 0) a->power_w = b->power_w;
    if (b->temperature_c >= 0) a->temperature_c = b->temperature_c;
    if (b->status[0]) lstrcpynW(a->status, b->status, PSUM_TEXT);
    a->charging = b->charging;
    a->discharging = b->discharging;
    a->relative_units = a->relative_units || b->relative_units;
    copy_if_empty(a->manufacturer, b->manufacturer, PSUM_TEXT);
    copy_if_empty(a->fru, b->fru, PSUM_TEXT);
    copy_if_empty(a->serial, b->serial, PSUM_TEXT);
    copy_if_empty(a->barcode, b->barcode, PSUM_TEXT);
    copy_if_empty(a->chemistry, b->chemistry, PSUM_TEXT);
    copy_if_empty(a->firmware, b->firmware, PSUM_TEXT);
    copy_if_empty(a->lenovo_health, b->lenovo_health, PSUM_TEXT);
    if (wcscmp(a->source, L"Unavailable") == 0) lstrcpynW(a->source, b->source, PSUM_TEXT);
    else if (wcscmp(a->source, b->source) != 0) lstrcpyW(a->source, L"Lenovo WMI + Windows WMI");
}
