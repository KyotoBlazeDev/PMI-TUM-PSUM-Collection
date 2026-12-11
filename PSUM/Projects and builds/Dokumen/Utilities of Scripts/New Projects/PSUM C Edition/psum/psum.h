#ifndef PSUM_H
#define PSUM_H

#ifndef UNICODE
#define UNICODE
#endif
#ifndef _UNICODE
#define _UNICODE
#endif
#include <windows.h>
#include <stdbool.h>
#include <stddef.h>

#define PSUM_MAX_BATTERIES 8
#define PSUM_TEXT 128

typedef struct BatteryData {
    int id;
    int remaining_pct;
    int cycle_count;
    double design_wh;
    double full_wh;
    double remaining_wh;
    double voltage_v;
    double power_w;
    double temperature_c;
    bool charging;
    bool discharging;
    bool relative_units;
    bool stale_lenovo_snapshot;
    bool cycle_from_windows;
    wchar_t manufacturer[PSUM_TEXT];
    wchar_t fru[PSUM_TEXT];
    wchar_t cached_lenovo_fru[PSUM_TEXT];
    wchar_t serial[PSUM_TEXT];
    wchar_t lenovo_serial[PSUM_TEXT];
    wchar_t windows_serial[PSUM_TEXT];
    wchar_t barcode[PSUM_TEXT];
    wchar_t chemistry[PSUM_TEXT];
    wchar_t firmware[PSUM_TEXT];
    wchar_t status[PSUM_TEXT];
    wchar_t lenovo_health[PSUM_TEXT];
    wchar_t source[PSUM_TEXT];
} BatteryData;

typedef struct BatteryHealth {
    double capacity_pct;
    double wear_pct;
    double energy_fill_pct;
    bool capacity_known;
    bool fill_known;
    bool inconsistent;
    wchar_t classification[24];
} BatteryHealth;

typedef struct PsumSnapshot {
    BatteryData batteries[PSUM_MAX_BATTERIES];
    size_t count;
    bool lenovo_available;
    bool windows_available;
    SYSTEM_POWER_STATUS system_power;
    wchar_t warning[512];
    FILETIME collected_at;
} PsumSnapshot;

void battery_init(BatteryData *battery);
void battery_merge(BatteryData *base, const BatteryData *supplement);
BatteryHealth analyze_health(const BatteryData *battery);
bool chemistry_decode(const wchar_t *raw, bool cim_enum, wchar_t *out, size_t capacity);
bool collect_lenovo(PsumSnapshot *snapshot);
bool collect_windows(PsumSnapshot *snapshot);
bool collect_all(PsumSnapshot *snapshot);
bool history_append_snapshot(const PsumSnapshot *snapshot);
bool history_get_path(wchar_t *path, size_t capacity);
int run_app(HINSTANCE instance, int show_command);

#endif
