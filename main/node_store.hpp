#pragma once

#include <array>
#include <cstdint>

#include "esp_err.h"

// Keeps the node's settings and its learned band across restarts in NVS.
//
// The settings are saved a few seconds after they change, whoever changed them: shell, data
// port or preset. The band is saved when the monitor first arms and then at most every
// 10 minutes while it changes. The firmware executes from PSRAM
// (CONFIG_SPIRAM_XIP_FROM_PSRAM), so flash writes do not stall the capture task.
namespace node_store {

inline constexpr uint32_t band_save_interval_s = 600;
inline constexpr uint32_t settings_format = 2;  // layout number of the settings record

struct Info {
    bool settings_saved;  // NVS holds settings
    bool band_saved;      // NVS holds a band
    bool restored;        // settings were loaded at boot
    uint32_t settings_writes;
    uint32_t band_writes;
    uint32_t errors;
    uint32_t last_band_save_s;  // uptime of the last band save, 0 for none
    uint32_t nvs_used_entries;
    uint32_t nvs_total_entries;
    std::array<char, 16> preset;  // last applied preset, empty for none
};

// Opens NVS. Call once at boot before the other functions.
esp_err_t init();
// Applies the saved settings and queues the saved band. Call once the capture task is idle.
void apply_saved();
// Task entry: saves settings and the band in the background.
void run(void *);
Info info();
// True while the running settings differ from the saved ones. Reads RAM only.
bool unsaved_changes();
// Records the preset name with the settings.
void set_preset(const char *name);
// Erases the saved settings and band. The running settings stay until the next restart.
esp_err_t forget();
// Diagnostic: erases and writes `sectors` 4 KB sectors of the storage partition and returns the
// longest erase in microseconds. Run it during a capture to check for FIFO overruns.
esp_err_t stress(uint32_t sectors, uint32_t &longest_us);

}  // namespace node_store
