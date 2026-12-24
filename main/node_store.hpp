#pragma once

#include <array>
#include <cstdint>

#include "esp_err.h"

// Keeps the node's settings and its learned band across restarts in NVS.
//
// Settings: every change of setup_changes.cpp is one revision. The store task saves it at once
// in two slots with a selection record (stored_settings.hpp, settings_slots.hpp), so a restart at
// any moment finds the complete old or the complete new settings. The data stream task never
// waits for flash: it only wakes the store task. The shell waits for the result.
// Band: saved when the monitor first arms and then at most every 10 minutes while it changes.
// The firmware executes from PSRAM (CONFIG_SPIRAM_XIP_FROM_PSRAM), so flash writes do not stall
// the capture task.
//
// Nothing here erases NVS on its own. When NVS cannot be opened, the node runs on its defaults,
// saves nothing and reports why.
namespace node_store {

inline constexpr uint32_t band_save_interval_s = 600;
inline constexpr uint32_t settings_format = 5;  // layout number of the settings record
inline constexpr uint32_t save_timeout_ms = 3000;

struct Info {
    bool settings_saved;       // flash holds settings this firmware can read
    bool band_saved;           // NVS holds a band
    bool restored;             // settings were loaded at boot
    uint32_t settings_writes;  // settings saves that reached flash since boot, migration included
    uint32_t band_writes;
    uint32_t errors;
    uint32_t last_band_save_s;  // uptime of the last band save, 0 for none
    uint32_t nvs_used_entries;
    uint32_t nvs_total_entries;
    std::array<char, 16> preset;  // last applied preset, empty for none
    uint32_t saved_revision;      // configRev in flash, valid with settings_saved
    const char *boot;             // what the node found at boot, nullptr before
    const char *problem;          // last storage problem, nullptr for none
    const char *band_problem;     // why the saved band does not apply, nullptr for none
    // Older firmware changed node/settings after the migration or the last save. Its values
    // were not taken over. Cleared by the next saved change.
    bool legacy_changed;
};

// Opens NVS. Call once at boot before the other functions. Never erases.
esp_err_t init();
// Applies the saved settings and queues the saved band, then lets changes and captures start
// (setup::ready()). Call once the capture task is idle, also when init() failed.
void apply_saved();
// Task entry: saves settings and the band in the background.
void run(void *);
Info info();
// True while the running settings are a revision that is not saved yet. Reads RAM only.
bool unsaved_changes();
// Records the preset name for info().
void set_preset(const char *name);
// Wakes the store task to save the current revision, or to erase the saved band after a baseline
// reset. Never waits.
void request_save();
// Waits until the store task has tried to save `revision`. nullptr when it is saved, otherwise
// the problem, such as "writeFailed", "blocked", "unavailable" or "timeout".
const char *wait_saved(uint32_t revision, uint32_t timeout_ms = save_timeout_ms);
// Erases the saved settings and band. The running settings stay until the next restart.
esp_err_t forget();
// Diagnostic: erases and writes `sectors` 4 KB sectors of the storage partition and returns the
// longest erase in microseconds. Run it during a capture to check for FIFO overruns.
esp_err_t stress(uint32_t sectors, uint32_t &longest_us);

}  // namespace node_store
