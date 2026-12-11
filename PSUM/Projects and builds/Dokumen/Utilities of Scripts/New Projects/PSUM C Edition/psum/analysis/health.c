#include "../psum.h"
#include <math.h>

BatteryHealth analyze_health(const BatteryData *b) {
    BatteryHealth h = {0};
    lstrcpyW(h.classification, L"N/A");
    if (!b || b->relative_units) return h;
    if (isfinite(b->full_wh) && isfinite(b->design_wh) &&
        b->full_wh > 0 && b->design_wh > 0) {
        h.capacity_pct = b->full_wh / b->design_wh * 100.0;
        if (!isfinite(h.capacity_pct)) return h;
        h.wear_pct = h.capacity_pct < 100.0 ? 100.0 - h.capacity_pct : 0.0;
        h.capacity_known = true;
        lstrcpyW(h.classification, h.capacity_pct >= 80.0 ? L"GOOD" :
                 h.capacity_pct >= 60.0 ? L"DEGRADED" : L"WORN");
    }
    if (isfinite(b->remaining_wh) && isfinite(b->full_wh) &&
        b->remaining_wh >= 0 && b->full_wh > 0) {
        h.energy_fill_pct = b->remaining_wh / b->full_wh * 100.0;
        h.fill_known = true;
        h.inconsistent = h.energy_fill_pct < 0 || h.energy_fill_pct > 100;
        if (b->remaining_pct >= 0 && b->remaining_pct <= 100 &&
            fabs(h.energy_fill_pct - b->remaining_pct) >= 15.0)
            h.inconsistent = true;
    }
    if (h.inconsistent) {
        h.capacity_known = h.fill_known = false;
        lstrcpyW(h.classification, L"UNCERTAIN");
    }
    return h;
}
