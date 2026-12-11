#include "../psum.h"

/* Match unique serials, or a single pack per provider when serials are absent. */
static void supplement_lenovo(PsumSnapshot *s,const PsumSnapshot *cached) {
    s->lenovo_available=cached->lenovo_available;
    if (!s->count) {
        s->count=cached->count;
        CopyMemory(s->batteries,cached->batteries,sizeof(s->batteries));
        return;
    }
    for (size_t i=0;i<s->count;i++) {
        BatteryData *b=&s->batteries[i];
        const BatteryData *match=NULL;
        size_t matches=0, live_matches=0;
        /* A single cached FRU can be displayed with explicit provenance even
           when Lenovo exposes no serial. It is not a verified current FRU. */
        if (s->count==1 && cached->count==1 &&
            (!b->windows_serial[0] || !cached->batteries[0].serial[0]))
            lstrcpynW(b->cached_lenovo_fru,cached->batteries[0].fru,PSUM_TEXT);
        bool single_without_serial=s->count==1 && cached->count==1 &&
            (!b->windows_serial[0] || !cached->batteries[0].serial[0]);
        if (!b->windows_serial[0] && !single_without_serial) continue;
        for (size_t k=0;k<s->count;k++)
            if (!lstrcmpiW(b->windows_serial,s->batteries[k].windows_serial)) live_matches++;
        for (size_t j=0;j<cached->count;j++)
            if (cached->batteries[j].serial[0] &&
                !lstrcmpiW(b->windows_serial,cached->batteries[j].serial)) {
                match=&cached->batteries[j]; matches++;
            }
        if (single_without_serial) match=&cached->batteries[0];
        if (single_without_serial || (matches==1 && live_matches==1)) {
            lstrcpynW(b->lenovo_serial,match->serial,PSUM_TEXT);
            lstrcpynW(b->lenovo_health,match->lenovo_health,PSUM_TEXT);
            if (b->cycle_count<0) b->cycle_count=match->cycle_count;
            if (!single_without_serial && !b->fru[0]) lstrcpynW(b->fru,match->fru,PSUM_TEXT);
            if (!b->barcode[0]) lstrcpynW(b->barcode,match->barcode,PSUM_TEXT);
            if (!b->manufacturer[0]) lstrcpynW(b->manufacturer,match->manufacturer,PSUM_TEXT);
            if (b->temperature_c<0 && match->temperature_c>=0) b->temperature_c=match->temperature_c;
            if (!b->firmware[0]) lstrcpynW(b->firmware,match->firmware,PSUM_TEXT);
            if (!b->chemistry[0]) lstrcpynW(b->chemistry,match->chemistry,PSUM_TEXT);
            lstrcpyW(b->source,L"Lenovo WMI + Windows WMI");
        } else if (s->count==1 && cached->count==1 && cached->batteries[0].serial[0]) {
            b->stale_lenovo_snapshot=true;
            lstrcpyW(b->source,L"Windows WMI (stale Lenovo snapshot ignored)");
        }
    }
}

bool collect_all(PsumSnapshot *s) {
    ZeroMemory(s,sizeof(*s));
    collect_windows(s);
    PsumSnapshot cached={0};
    collect_lenovo(&cached);
    supplement_lenovo(s,&cached);
    SYSTEM_POWER_STATUS power;
    memset(&s->system_power,0xff,sizeof(s->system_power));
    if (GetSystemPowerStatus(&power)) s->system_power=power;
    GetSystemTimeAsFileTime(&s->collected_at);
    if (!s->count) {
        lstrcpyW(s->warning,L"Battery telemetry is unavailable. No sample values are shown.");
        return false;
    }
    bool replacement=false;
    for (size_t i=0;i<s->count;i++) if (s->batteries[i].stale_lenovo_snapshot) replacement=true;
    if (replacement)
        lstrcpyW(s->warning,L"Battery replacement detected: Lenovo's cached identity differs from Windows. Stale Lenovo health and cycle data were ignored.");
    else if (!s->lenovo_available)
        lstrcpyW(s->warning,L"Showing live Windows battery data. Lenovo WMI is unavailable.");
    else if (!s->windows_available)
        lstrcpyW(s->warning,L"Live Windows battery data is unavailable; showing the Lenovo snapshot.");
    else
        lstrcpyW(s->warning,L"Live Windows readings with Lenovo data from Vantage's scheduled snapshot.");
    return true;
}
