#include "../psum.h"
#include <shlobj.h>
#include <stdio.h>
#include <string.h>
#include <math.h>

/*
 * UTF-8 JSON Lines history. Each line is an independent RFC 8259 JSON value,
 * so an interrupted final append cannot invalidate earlier observations.
 * Identifiers and raw provider payloads are deliberately excluded.
 */

bool history_get_path(wchar_t *path, size_t capacity) {
    PWSTR local = NULL;
    if (FAILED(SHGetKnownFolderPath(&FOLDERID_LocalAppData, KF_FLAG_CREATE, NULL, &local)))
        return false;
    wchar_t vendor[MAX_PATH], app[MAX_PATH];
    swprintf_s(vendor, MAX_PATH, L"%s\\KyotoBlazeDev", local);
    swprintf_s(app, MAX_PATH, L"%s\\PSUM C Edition", vendor);
    CoTaskMemFree(local);
    if (!CreateDirectoryW(vendor, NULL) && GetLastError()!=ERROR_ALREADY_EXISTS) return false;
    if (!CreateDirectoryW(app, NULL) && GetLastError()!=ERROR_ALREADY_EXISTS) return false;
    return swprintf_s(path, capacity, L"%s\\history.jsonl", app) > 0;
}

static void json_double(char *out, size_t cap, double value) {
    if (!isfinite(value) || value < 0) strcpy_s(out, cap, "null");
    else sprintf_s(out, cap, "%.4f", value);
}

static bool write_all(HANDLE file, const char *data, DWORD length) {
    DWORD total = 0;
    while (total < length) {
        DWORD written = 0;
        if (!WriteFile(file, data + total, length - total, &written, NULL) || !written)
            return false;
        total += written;
    }
    return true;
}

static const char *source_code(const BatteryData *b) {
    if (b->stale_lenovo_snapshot) return "windows_stale_lenovo_ignored";
    if (wcsstr(b->source,L"+")!=NULL) return "lenovo_windows";
    if (wcsstr(b->source,L"Lenovo")!=NULL) return "lenovo";
    if (wcsstr(b->source,L"Windows")!=NULL) return "windows";
    return "unavailable";
}

static const char *state_code(const BatteryData *b) {
    if (b->charging) return "charging";
    if (b->discharging) return "discharging";
    if (b->remaining_pct>=95) return "full";
    return "idle_or_unknown";
}

bool history_append_snapshot(const PsumSnapshot *snapshot) {
    if (!snapshot || !snapshot->count || snapshot->count > PSUM_MAX_BATTERIES) return false;
    wchar_t path[MAX_PATH];
    if (!history_get_path(path, MAX_PATH)) return false;
    HANDLE file=CreateFileW(path,GENERIC_READ|GENERIC_WRITE,FILE_SHARE_READ,NULL,OPEN_ALWAYS,
                            FILE_ATTRIBUTE_NORMAL,NULL);
    if (file==INVALID_HANDLE_VALUE) return false;
    OVERLAPPED lock={0};
    if (!LockFileEx(file,LOCKFILE_EXCLUSIVE_LOCK,0,MAXDWORD,MAXDWORD,&lock)) {
        CloseHandle(file); return false;
    }
    LARGE_INTEGER end;
    end.QuadPart=0;
    if (!SetFilePointerEx(file,end,NULL,FILE_END)) {
        UnlockFileEx(file,0,MAXDWORD,MAXDWORD,&lock);
        CloseHandle(file);
        return false;
    }
    SYSTEMTIME utc;
    FileTimeToSystemTime(&snapshot->collected_at,&utc);
    bool ok=true;
    for (size_t i=0;i<snapshot->count;i++) {
        LARGE_INTEGER record_start;
        if (!SetFilePointerEx(file,end,&record_start,FILE_CURRENT)) {ok=false;break;}
        const BatteryData *b=&snapshot->batteries[i];
        BatteryHealth h=analyze_health(b);
        char remaining_pct[32],cycle_count[32],remaining_wh[32],fcc_wh[32],design_wh[32],health_pct[32];
        char voltage[32],temperature[32],power[32];
        json_double(remaining_wh,sizeof(remaining_wh),b->remaining_wh);
        json_double(fcc_wh,sizeof(fcc_wh),b->full_wh);
        json_double(design_wh,sizeof(design_wh),b->design_wh);
        if (h.capacity_known) sprintf_s(health_pct,sizeof(health_pct),"%.4f",h.capacity_pct); else strcpy_s(health_pct,sizeof(health_pct),"null");
        json_double(voltage,sizeof(voltage),b->voltage_v);
        json_double(temperature,sizeof(temperature),b->temperature_c);
        json_double(power,sizeof(power),b->power_w);
        if (b->remaining_pct>=0) sprintf_s(remaining_pct,sizeof(remaining_pct),"%d",b->remaining_pct); else strcpy_s(remaining_pct,sizeof(remaining_pct),"null");
        if (b->cycle_count>=0 && (!b->stale_lenovo_snapshot || b->cycle_from_windows)) sprintf_s(cycle_count,sizeof(cycle_count),"%d",b->cycle_count); else strcpy_s(cycle_count,sizeof(cycle_count),"null");
        char line[2048];
        int count=sprintf_s(line,sizeof(line),
            "{\"schema_version\":1,\"timestamp_utc\":\"%04u-%02u-%02uT%02u:%02u:%02u.%03uZ\","
            "\"pack_index\":%zu,\"source\":\"%s\",\"state\":\"%s\","
            "\"remaining_pct\":%s,\"remaining_wh\":%s,\"fcc_wh\":%s,\"design_wh\":%s,"
            "\"health_pct\":%s,\"cycle_count\":%s,\"voltage_v\":%s,"
            "\"temperature_c\":%s,\"power_w\":%s,\"relative_units\":%s,"
            "\"replacement_detected\":%s}\r\n",
            utc.wYear,utc.wMonth,utc.wDay,utc.wHour,utc.wMinute,utc.wSecond,utc.wMilliseconds,
            i+1,source_code(b),state_code(b),
            remaining_pct,remaining_wh,fcc_wh,design_wh,health_pct,cycle_count,
            voltage,temperature,power,b->relative_units?"true":"false",b->stale_lenovo_snapshot?"true":"false");
        if (count<0) {ok=false;break;}
        if (!write_all(file,line,(DWORD)count)) {
            /* Preserve JSONL validity by removing an incomplete final record. */
            SetFilePointerEx(file,record_start,NULL,FILE_BEGIN);
            SetEndOfFile(file);
            ok=false;
            break;
        }
    }
    if (ok) ok=FlushFileBuffers(file)!=0;
    UnlockFileEx(file,0,MAXDWORD,MAXDWORD,&lock);
    CloseHandle(file);
    return ok;
}
