#include "wmi.h"

static bool number_any(IWbemClassObject *r, double *v, const wchar_t **names, size_t n) {
    for (size_t i=0; i<n; ++i) if (wmi_number(r, names[i], v)) return true;
    return false;
}
static bool int_any(IWbemClassObject *r, int *v, const wchar_t **names, size_t n) {
    for (size_t i=0; i<n; ++i) if (wmi_int(r, names[i], v)) return true;
    return false;
}
static bool text_any(IWbemClassObject *r, wchar_t *v, size_t cap, const wchar_t **names, size_t n) {
    for (size_t i=0; i<n; ++i) if (wmi_text(r, names[i], v, cap)) return true;
    return false;
}
#define COUNT(a) (sizeof(a)/sizeof((a)[0]))

static void odometer_row(IWbemClassObject *r, void *context) {
    PsumSnapshot *s=context;
    const wchar_t *names[]={L"Battery_cycles",L"BatteryCycles",L"CycleCount"};
    int cycles=-1;
    /* An aggregate odometer cannot safely be attributed to multiple packs. */
    if (s->count==1 && s->batteries[0].cycle_count<0 &&
        int_any(r,&cycles,names,COUNT(names)) && cycles>=0)
        s->batteries[0].cycle_count=cycles;
}

static void battery_row(IWbemClassObject *r, void *context) {
    PsumSnapshot *s = context;
    if (s->count >= PSUM_MAX_BATTERIES) return;
    BatteryData *b = &s->batteries[s->count++];
    battery_init(b);
    const wchar_t *id[] = {L"BatteryId",L"Tag",L"BatteryNumber"};
    const wchar_t *pct[] = {L"RemainingPercentage",L"EstimatedChargeRemaining",L"ChargeRemaining",L"ChargeLevel",L"Percent",L"BatteryPercent",L"CurrentCharge"};
    const wchar_t *design[] = {L"DesignCapacity",L"DesignedCapacity"};
    const wchar_t *full[] = {L"FullChargeCapacity",L"FullChargedCapacity",L"LastFullCharge"};
    const wchar_t *remain[] = {L"RemainingCapacity",L"CurrentCapacity",L"ChargeRemainingmWh"};
    const wchar_t *cycles[] = {L"CycleCount",L"Cycles",L"BatteryCycleCount",L"BatteryCycles",L"AccumulatedCycles"};
    const wchar_t *manufacturer[] = {L"Manufacturer",L"ManufactureName",L"Make"};
    const wchar_t *fru[] = {L"FRUPartNumber",L"FruPartNumber",L"FRU",L"PartNumber"};
    const wchar_t *health[] = {L"BatteryHealth",L"HealthStatus",L"Health"};
    const wchar_t *serial[] = {L"SerialNumber",L"Serial"};
    const wchar_t *temperature[] = {L"Temperature",L"BatteryTemperature",L"TemperatureC"};
    int_any(r,&b->id,id,COUNT(id)); int_any(r,&b->remaining_pct,pct,COUNT(pct));
    int_any(r,&b->cycle_count,cycles,COUNT(cycles));
    if (number_any(r,&b->design_wh,design,COUNT(design)) && b->design_wh>200) b->design_wh /= 1000.0;
    if (number_any(r,&b->full_wh,full,COUNT(full)) && b->full_wh>200) b->full_wh /= 1000.0;
    if (number_any(r,&b->remaining_wh,remain,COUNT(remain)) && b->remaining_wh>200) b->remaining_wh /= 1000.0;
    if (wmi_number(r,L"Voltage",&b->voltage_v) && b->voltage_v>100) b->voltage_v /= 1000.0;
    if (wmi_number(r,L"Wattage",&b->power_w) && (b->power_w>200 || b->power_w<-200)) b->power_w /= 1000.0;
    if (number_any(r,&b->temperature_c,temperature,COUNT(temperature)) && b->temperature_c > 200) b->temperature_c = b->temperature_c / 10.0 - 273.15;
    text_any(r,b->manufacturer,PSUM_TEXT,manufacturer,COUNT(manufacturer));
    text_any(r,b->fru,PSUM_TEXT,fru,COUNT(fru));
    text_any(r,b->serial,PSUM_TEXT,serial,COUNT(serial));
    lstrcpynW(b->lenovo_serial,b->serial,PSUM_TEXT);
    text_any(r,b->lenovo_health,PSUM_TEXT,health,COUNT(health));
    wmi_text(r,L"BarCode",b->barcode,PSUM_TEXT);
    wchar_t raw_chemistry[PSUM_TEXT];
    if (wmi_text(r,L"DeviceChemistry",raw_chemistry,PSUM_TEXT) ||
        wmi_text(r,L"Chemistry",raw_chemistry,PSUM_TEXT))
        chemistry_decode(raw_chemistry,false,b->chemistry,PSUM_TEXT);
    wmi_text(r,L"FirmwareVersion",b->firmware,PSUM_TEXT);
    wmi_text(r,L"Status",b->status,PSUM_TEXT);
    lstrcpyW(b->source,L"Lenovo WMI");
}

bool collect_lenovo(PsumSnapshot *snapshot) {
    size_t before = snapshot->count;
    bool ok = wmi_query(L"ROOT\\Lenovo", L"Lenovo_Battery", battery_row, snapshot);
    if (ok) wmi_query(L"ROOT\\Lenovo",L"Lenovo_Odometer",odometer_row,snapshot);
    snapshot->lenovo_available = ok && snapshot->count > before;
    return snapshot->lenovo_available;
}
