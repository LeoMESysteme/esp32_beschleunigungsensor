#include "node_store.hpp"

#include <algorithm>
#include <atomic>
#include <cstring>
#include <mutex>
#include <optional>

#include "data_stream.hpp"
#include "esp_check.h"
#include "esp_log.h"
#include "esp_partition.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "monitor.hpp"
#include "nvs.h"
#include "nvs_flash.h"
#include "settings_slots.hpp"
#include "setup_changes.hpp"
#include "stored_settings.hpp"
#include "xyz_capture.hpp"

namespace node_store {
namespace {

static_assert(settings_format == stored_settings::format);

constexpr char TAG[] = "node_store";
constexpr char NAMESPACE[] = "node";
constexpr char LEGACY_KEY[] = "settings";  // formats 1 and 2, read only: older firmware uses it
constexpr char BAND_KEY[] = "band";

using settings_slots::Key;
using settings_slots::Read;
using settings_slots::Saved;

portMUX_TYPE info_lock = portMUX_INITIALIZER_UNLOCKED;
Info shared{};
nvs_handle_t handle;
bool opened;
// Revisions of the store task. Written under info_lock.
uint32_t attempted_revision;
std::atomic<TaskHandle_t> store_task{nullptr};

const char *key_name(Key key)
{
    switch (key) {
        case Key::slot_a:
            return "set.a";
        case Key::slot_b:
            return "set.b";
        case Key::marker:
            return "set.sel";
        case Key::legacy_mark:
            return "set.leg";
    }
    return "set.sel";
}

// The slots in NVS. nvs_set_blob writes the new value before it erases the old one, and
// ESP_ERR_NVS_REMOVE_FAILED reports a value that was written although the call failed: such a
// result is unclear, and settings_slots reads the selection again.
class NvsBackend final : public settings_slots::Backend {
public:
    Read read(Key key, std::span<uint8_t> out, size_t &size) override
    {
        size = out.size();
        const esp_err_t error = nvs_get_blob(handle, key_name(key), out.data(), &size);
        return error == ESP_OK                  ? Read::found
               : error == ESP_ERR_NVS_NOT_FOUND ? Read::missing
                                                : Read::failed;
    }

    bool write(Key key, std::span<const uint8_t> data) override
    {
        esp_err_t error = nvs_set_blob(handle, key_name(key), data.data(), data.size());
        if (error == ESP_OK) {
            error = nvs_commit(handle);
        }
        if (error != ESP_OK) {
            ESP_LOGW(TAG, "writing %s failed: %s", key_name(key), esp_err_to_name(error));
        }
        return error == ESP_OK;
    }
};

// The slots are used by the store task, by apply_saved() before it starts and by forget().
std::mutex store_lock;
NvsBackend backend;
settings_slots::Store slots(backend);
bool may_save;
// node/settings of older firmware at boot, and whether the slots hold its mark.
std::optional<uint32_t> legacy_crc;
bool legacy_marked;

// Band state of the store task.
std::array<uint8_t, stored_settings::band_bytes> saved_band{};
size_t saved_band_size;
uint8_t band_range;  // range the band in use was learned with, 0 when not known
bool band_mixed;     // the range changed while this band went on: it is not saved any more
uint32_t last_learned;
uint32_t resets_seen;    // resets track_band_range() knows
uint32_t resets_erased;  // resets after which the saved band was erased
bool erase_failed;       // reported once, tried again every second

void set_band_problem(const char *problem)
{
    portENTER_CRITICAL(&info_lock);
    shared.band_problem = problem;
    portEXIT_CRITICAL(&info_lock);
}

bool write_band(const uint8_t *data, size_t size)
{
    esp_err_t error = nvs_set_blob(handle, BAND_KEY, data, size);
    if (error == ESP_OK) {
        error = nvs_commit(handle);
    }
    if (error != ESP_OK) {
        ESP_LOGW(TAG, "saving the band failed: %s", esp_err_to_name(error));
    }
    return error == ESP_OK;
}

void refresh_nvs_stats()
{
    nvs_stats_t stats{};
    if (nvs_get_stats(nullptr, &stats) == ESP_OK) {
        portENTER_CRITICAL(&info_lock);
        shared.nvs_used_entries = stats.used_entries;
        shared.nvs_total_entries = stats.total_entries;
        portEXIT_CRITICAL(&info_lock);
    }
}

// Records the result of a settings save for `revision`.
void saved(uint32_t revision, Saved result)
{
    const bool ok = result == Saved::written || result == Saved::unchanged;
    portENTER_CRITICAL(&info_lock);
    attempted_revision = revision;
    if (ok) {
        shared.settings_saved = true;
        shared.saved_revision = revision;
        shared.problem = nullptr;
        shared.settings_writes += result == Saved::written ? 1 : 0;
    } else {
        ++shared.errors;
        shared.problem = settings_slots::name(result);
    }
    portEXIT_CRITICAL(&info_lock);
    if (!ok) {
        ESP_LOGW(TAG, "settings revision %u not saved: %s", static_cast<unsigned>(revision),
                 settings_slots::name(result));
    }
}

// Saves the current revision once. A failed revision is not tried again: the next change is.
void save_settings()
{
    if (!setup::ready()) {
        return;
    }
    const setup::SetPoint point = setup::set_point();
    portENTER_CRITICAL(&info_lock);
    const bool done = point.revision == attempted_revision;
    portEXIT_CRITICAL(&info_lock);
    if (done) {
        return;
    }
    static settings_slots::Record record;  // static: too large for the task stack
    Saved result = Saved::blocked;
    {
        const std::lock_guard guard(store_lock);
        if (may_save) {
            // The apply request is saved with the revision it made, so that its repetition is
            // recognised after a restart. Other revisions have none.
            stored_settings::record({point.values, point.preset}, point.revision,
                                    point.request.data(), point.request_crc, record);
            result = slots.save(record);
            // A saved change acknowledges node/settings as it is now.
            if ((result == Saved::written || result == Saved::unchanged) && legacy_crc &&
                !legacy_marked) {
                legacy_marked = slots.set_legacy_mark(*legacy_crc);
            }
        }
    }
    saved(point.revision, result);
    if (legacy_marked) {
        portENTER_CRITICAL(&info_lock);
        shared.legacy_changed = false;
        portEXIT_CRITICAL(&info_lock);
    }
    refresh_nvs_stats();
}

// Restores the band if it was learned with the restored range and learning settings.
void restore_band()
{
    size_t size = saved_band.size() + 1;  // one more: a longer record does not fit and is unknown
    static std::array<uint8_t, stored_settings::band_bytes + 1> bytes;
    const esp_err_t error = nvs_get_blob(handle, BAND_KEY, bytes.data(), &size);
    if (error == ESP_ERR_NVS_NOT_FOUND) {
        return;
    }
    portENTER_CRITICAL(&info_lock);
    shared.band_saved = true;
    portEXIT_CRITICAL(&info_lock);
    static monitor::SavedBand band;
    const stored_settings::BandFit fit =
        error == ESP_OK
            ? stored_settings::check_band({bytes.data(), size}, capture::requested_range(),
                                          monitor::settings(), band)
            : stored_settings::BandFit::unreadable;
    if (fit != stored_settings::BandFit::ok) {
        // Not loaded. It stays until a new band replaces it or the baseline is reset.
        set_band_problem(stored_settings::name(fit));
        ESP_LOGI(TAG, "saved band not restored: %s", stored_settings::name(fit));
        return;
    }
    std::memcpy(saved_band.data(), bytes.data(), size);
    saved_band_size = size;
    band_range = capture::requested_range();
    monitor::restore_band(band);
    ESP_LOGI(TAG, "band queued for restore (basis %u windows)", static_cast<unsigned>(band.basis));
}

void apply(const stored_settings::Settings &stored)
{
    setup::Values values = stored.values;
    const bool complete = setup::restore(values);
    if (std::strcmp(values.mode, "raw") != 0) {
        data_stream::control(std::strcmp(values.mode, "monitor") == 0
                                 ? data_stream::Command::monitor
                                 : data_stream::Command::gsvmulti);
    }
    if (std::strcmp(values.output, "tcp") == 0) {
        data_stream::control(data_stream::Command::tcp);
    }
    set_preset(stored.preset.data());
    portENTER_CRITICAL(&info_lock);
    shared.restored = true;
    portEXIT_CRITICAL(&info_lock);
    ESP_LOGI(TAG, "settings restored%s", complete ? "" : ", some values refused");
}

void save_band(const monitor::Status &status, int64_t now, bool &saved_this_boot,
               int64_t &last_save)
{
    static std::array<uint8_t, stored_settings::band_bytes> band;
    const size_t size = stored_settings::encode_band(status, band_range, band);
    const bool same =
        size == saved_band_size && std::memcmp(band.data(), saved_band.data(), size) == 0;
    const bool due =
        !saved_this_boot || now - last_save >= int64_t{band_save_interval_s} * 1'000'000;
    if (same || !due) {
        return;
    }
    const bool ok = write_band(band.data(), size);
    portENTER_CRITICAL(&info_lock);
    if (ok) {
        ++shared.band_writes;
        shared.band_saved = true;
        shared.band_problem = nullptr;  // a band of this boot replaced the one that did not fit
        shared.last_band_save_s = static_cast<uint32_t>(now / 1'000'000);
    } else {
        ++shared.errors;
    }
    portEXIT_CRITICAL(&info_lock);
    if (ok) {
        std::memcpy(saved_band.data(), band.data(), size);
        saved_band_size = size;
        saved_this_boot = true;
        last_save = now;
    }
    refresh_nvs_stats();
}

bool forget_band()
{
    esp_err_t error = nvs_erase_key(handle, BAND_KEY);
    if (error == ESP_OK) {
        error = nvs_commit(handle);
    }
    const bool ok = error == ESP_OK || error == ESP_ERR_NVS_NOT_FOUND;
    if (ok) {
        saved_band_size = 0;
    } else if (!erase_failed) {
        ESP_LOGW(TAG, "erasing the band failed: %s", esp_err_to_name(error));
    }
    portENTER_CRITICAL(&info_lock);
    if (ok) {
        shared.band_saved = false;
        shared.band_problem = nullptr;
    } else if (!erase_failed) {
        ++shared.errors;
    }
    portEXIT_CRITICAL(&info_lock);
    erase_failed = !ok;
    return ok;
}

// Follows which range the band in use was learned with. A band that went on over a change of the
// range mixes both ranges: it is not saved, so a restart does not load it as a band of either.
void track_band_range(const monitor::Status &status)
{
    if (status.resets != resets_seen || status.learned_windows < last_learned ||
        (status.learned_windows == 0 && status.set_size == 0)) {
        band_range = 0;  // learning starts anew, or nothing is learned
        if (band_mixed) {
            set_band_problem(nullptr);
        }
        band_mixed = false;
    }
    resets_seen = status.resets;
    last_learned = status.learned_windows;
    const capture::Snapshot capture = capture::snapshot();
    if (!capture.has_session || status.learned_windows == 0) {
        return;
    }
    if (band_range == 0) {
        band_range = capture.range_g;
    } else if (capture.range_g != band_range && !band_mixed) {
        band_mixed = true;
        set_band_problem("rangeChanged");
        ESP_LOGI(TAG, "range changed during learning, the band is not saved any more");
    }
}

}  // namespace

esp_err_t init()
{
    // ESP_ERR_NVS_NO_FREE_PAGES and ESP_ERR_NVS_NEW_VERSION_FOUND would need an erase of the whole
    // partition, Wi-Fi credentials included. The node does not do that on its own: it runs on its
    // defaults, saves nothing and reports the reason. `store forget` cannot help either; the
    // partition must be erased on purpose, for example with a flash tool.
    const esp_err_t error = nvs_flash_init();
    const char *problem = error == ESP_ERR_NVS_NO_FREE_PAGES       ? "nvsNoFreePages"
                          : error == ESP_ERR_NVS_NEW_VERSION_FOUND ? "nvsNewVersion"
                          : error != ESP_OK                        ? "nvsFailed"
                                                                   : nullptr;
    if (problem == nullptr) {
        const esp_err_t open = nvs_open(NAMESPACE, NVS_READWRITE, &handle);
        problem = open != ESP_OK ? "nvsFailed" : nullptr;
        opened = open == ESP_OK;
        if (!opened) {
            ESP_LOGE(TAG, "open NVS: %s", esp_err_to_name(open));
        }
    } else {
        ESP_LOGE(TAG, "NVS unusable (%s), running on defaults without saving: %s", problem,
                 esp_err_to_name(error));
    }
    portENTER_CRITICAL(&info_lock);
    shared.problem = problem;
    shared.boot = opened ? nullptr : "unavailable";
    portEXIT_CRITICAL(&info_lock);
    return opened ? ESP_OK : (error != ESP_OK ? error : ESP_FAIL);
}

void apply_saved()
{
    static stored_settings::Boot boot;  // static: holds a record, too large for the stack
    const setup::Values defaults = setup::requested();
    if (!opened) {
        setup::finish_restore(0, {}, defaults);
        return;
    }
    static std::array<uint8_t, 128> legacy;
    size_t size = legacy.size();
    const esp_err_t error = nvs_get_blob(handle, LEGACY_KEY, legacy.data(), &size);
    std::optional<std::span<const uint8_t>> old;
    if (error == ESP_OK) {
        old = std::span<const uint8_t>(legacy.data(), size);
    } else if (error != ESP_ERR_NVS_NOT_FOUND) {
        old = std::span<const uint8_t>();  // exists, but cannot be read: reported as unreadable
    }
    {
        const std::lock_guard guard(store_lock);
        boot = stored_settings::boot(slots, old);
        may_save = stored_settings::may_save(boot);
        legacy_crc = boot.legacy_crc;
        legacy_marked = boot.legacy_marked;
    }
    const bool loaded = boot.source == stored_settings::Source::slots ||
                        boot.source == stored_settings::Source::migrated;
    if (loaded) {
        apply(boot.settings);
    }
    const bool migrated = boot.migration == Saved::written;
    portENTER_CRITICAL(&info_lock);
    shared.boot = stored_settings::name(boot.source);
    shared.settings_saved = boot.source == stored_settings::Source::slots || migrated;
    shared.saved_revision = shared.settings_saved ? boot.revision : 0;
    shared.settings_writes = migrated ? 1 : 0;
    shared.legacy_changed = boot.legacy_changed;
    // fallback: the selected copy was damaged or missing, the other complete copy is in use.
    shared.problem = boot.legacy_unreadable                           ? "legacyUnreadable"
                     : boot.slots == settings_slots::Loaded::fallback ? "fallback"
                     : boot.migration && !migrated ? settings_slots::name(*boot.migration)
                     : !may_save                   ? "blocked"
                                                   : nullptr;
    // A migration that failed is not repeated in this boot, a change is.
    attempted_revision = boot.revision;
    portEXIT_CRITICAL(&info_lock);
    if (boot.source != stored_settings::Source::none) {
        ESP_LOGI(TAG, "settings at boot: %s, revision %u", stored_settings::name(boot.source),
                 static_cast<unsigned>(boot.revision));
    }
    if (boot.legacy_changed) {
        ESP_LOGW(TAG, "older firmware changed node/settings after the migration, not taken over");
    }
    restore_band();
    setup::finish_restore(boot.revision, boot.settings.preset.data(),
                          loaded ? boot.settings.values : defaults, boot.record.request_id.data(),
                          boot.record.request_crc);
    refresh_nvs_stats();
}

void run(void *)
{
    store_task.store(xTaskGetCurrentTaskHandle(), std::memory_order_release);
    int64_t last_band_save = 0;
    bool band_saved_this_boot = false;
    while (true) {
        // A change wakes the task at once. Otherwise the band is checked every second.
        ulTaskNotifyTake(pdTRUE, pdMS_TO_TICKS(1000));
        if (!opened) {
            continue;
        }
        save_settings();

        // A reset forgets the saved band as well, also while no capture runs. Otherwise a restart
        // before the new band is learned would arm the node with the old one.
        const uint32_t resets = monitor::reset_requests();
        if (resets != resets_erased && forget_band()) {
            resets_erased = resets;
            band_saved_this_boot = false;  // save the next band as soon as it is learned
        }

        // Band: after the first window of this boot, when a restore had its chance.
        static monitor::Status status;  // static: too large for the task stack
        const uint32_t final_windows = monitor::window_count();  // first, see its comment
        status = monitor::status();
        if (status.window_count == 0) {
            continue;
        }
        track_band_range(status);
        const bool armed =
            status.phase == monitor::Phase::armed || status.phase == monitor::Phase::event;
        // A band from before a reset is never saved: the reset may not have reached a window yet.
        // Nor is one whose learned runs are still being searched.
        if (armed && status.set_size > 0 && band_range != 0 && !band_mixed &&
            status.resets == monitor::reset_requests() && status.window_count == final_windows) {
            save_band(status, esp_timer_get_time(), band_saved_this_boot, last_band_save);
        }
    }
}

Info info()
{
    portENTER_CRITICAL(&info_lock);
    const Info copy = shared;
    portEXIT_CRITICAL(&info_lock);
    return copy;
}

bool unsaved_changes()
{
    const uint32_t revision = setup::revision();
    portENTER_CRITICAL(&info_lock);
    // Revision 0 is the firmware default, which needs no saving.
    const bool saved = shared.settings_saved ? shared.saved_revision == revision : revision == 0;
    portEXIT_CRITICAL(&info_lock);
    return !saved;
}

void set_preset(const char *name)
{
    std::array<char, 16> copy{};
    std::strncpy(copy.data(), name, copy.size() - 1);
    portENTER_CRITICAL(&info_lock);
    shared.preset = copy;
    portEXIT_CRITICAL(&info_lock);
}

void request_save()
{
    if (TaskHandle_t task = store_task.load(std::memory_order_acquire)) {
        xTaskNotifyGive(task);
    }
}

const char *wait_saved(uint32_t revision, uint32_t timeout_ms)
{
    for (uint32_t waited = 0;; waited += 10) {
        portENTER_CRITICAL(&info_lock);
        // Revision 0 is the firmware default, which needs no saving.
        const bool saved =
            shared.settings_saved ? shared.saved_revision >= revision : revision == 0;
        const bool tried = attempted_revision >= revision;
        const char *problem = shared.problem;
        portEXIT_CRITICAL(&info_lock);
        if (saved) {
            return nullptr;
        }
        if (!opened) {
            return "unavailable";
        }
        if (tried) {
            return problem != nullptr ? problem : "notSaved";
        }
        if (waited >= timeout_ms) {
            return "timeout";
        }
        vTaskDelay(pdMS_TO_TICKS(10));
    }
}

esp_err_t forget()
{
    ESP_RETURN_ON_FALSE(opened, ESP_ERR_INVALID_STATE, TAG, "NVS not open");
    const std::lock_guard guard(store_lock);
    ESP_RETURN_ON_ERROR(nvs_erase_all(handle), TAG, "erase");
    ESP_RETURN_ON_ERROR(nvs_commit(handle), TAG, "commit");
    slots.load();
    may_save = true;
    portENTER_CRITICAL(&info_lock);
    shared.settings_saved = false;
    shared.band_saved = false;
    shared.problem = nullptr;
    shared.band_problem = nullptr;
    portEXIT_CRITICAL(&info_lock);
    return ESP_OK;
}

esp_err_t stress(uint32_t sectors, uint32_t &longest_us)
{
    longest_us = 0;
    const esp_partition_t *storage =
        esp_partition_find_first(ESP_PARTITION_TYPE_DATA, ESP_PARTITION_SUBTYPE_ANY, "storage");
    ESP_RETURN_ON_FALSE(storage != nullptr, ESP_ERR_NOT_FOUND, TAG, "no storage partition");
    constexpr size_t SECTOR = 4096;
    static std::array<uint8_t, 256> pattern;
    pattern.fill(0x5A);
    for (uint32_t i = 0; i < sectors; ++i) {
        const size_t offset = (i * SECTOR) % storage->size;
        const int64_t start = esp_timer_get_time();
        ESP_RETURN_ON_ERROR(esp_partition_erase_range(storage, offset, SECTOR), TAG, "erase");
        longest_us = std::max(longest_us, static_cast<uint32_t>(esp_timer_get_time() - start));
        ESP_RETURN_ON_ERROR(esp_partition_write(storage, offset, pattern.data(), pattern.size()),
                            TAG, "write");
        vTaskDelay(1);
    }
    return ESP_OK;
}

}  // namespace node_store
