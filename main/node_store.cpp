#include "node_store.hpp"

#include <algorithm>
#include <cstring>
#include <type_traits>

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
#include "processing.hpp"
#include "setup_changes.hpp"
#include "xyz_capture.hpp"

namespace node_store {
namespace {

constexpr char TAG[] = "node_store";
constexpr char NAMESPACE[] = "node";
constexpr char SETTINGS_KEY[] = "settings";
constexpr char BAND_KEY[] = "band";
// Record tags: a new layout gets a new tag, and an unknown tag is ignored at boot.
constexpr uint32_t SETTINGS_TAG = 0x4E530000 + settings_format;  // "NS", 2 adds the output
constexpr uint32_t SETTINGS_TAG_V1 = 0x4E530001;  // layout 1, read without the output
constexpr uint32_t BAND_TAG = 0x4E420001;         // "NB", layout 1
constexpr int64_t SETTINGS_DELAY_US = 2'000'000;

// Records are packed field by field, so struct padding never reaches flash or a comparison.
struct Record {
    std::array<uint8_t, 256> bytes{};
    size_t size = 0;

    template <typename T>
    void put(const T &value)
    {
        static_assert(std::is_trivially_copyable_v<T>);
        std::memcpy(bytes.data() + size, &value, sizeof(T));
        size += sizeof(T);
    }
    bool operator==(const Record &other) const
    {
        return size == other.size && std::memcmp(bytes.data(), other.bytes.data(), size) == 0;
    }
};

struct Reader {
    const uint8_t *data;
    size_t size;
    size_t pos = 0;

    template <typename T>
    bool get(T &value)
    {
        if (pos + sizeof(T) > size) {
            return false;
        }
        std::memcpy(&value, data + pos, sizeof(T));
        pos += sizeof(T);
        return true;
    }
};

portMUX_TYPE info_lock = portMUX_INITIALIZER_UNLOCKED;
Info shared{};
nvs_handle_t handle;
bool opened;
Record saved_settings;  // written under info_lock
Record saved_band;

uint8_t mode_code()
{
    const char *mode = data_stream::mode_name();
    return std::strcmp(mode, "monitor") == 0 ? 1 : std::strcmp(mode, "gsvmulti") == 0 ? 2 : 0;
}

Record settings_record()
{
    const monitor::Settings s = monitor::settings();
    const capture::SpiSettings spi = capture::spi_settings();
    Record r;
    r.put(SETTINGS_TAG);
    r.put(static_cast<uint8_t>(s.enabled));
    r.put(s.k);
    r.put(s.floor);
    r.put(s.learn_s);
    r.put(s.pre_s);
    r.put(s.post_s);
    r.put(s.max_s);
    r.put(s.rhythm_threshold);
    r.put(static_cast<uint8_t>(s.drop));
    r.put(static_cast<uint8_t>(s.fixed));
    r.put(s.horizon_s);
    r.put(s.quantile);
    r.put(processing::requested_spectrum_interval());
    r.put(static_cast<int32_t>(spi.clock_hz));
    r.put(static_cast<uint8_t>(spi.dma));
    r.put(static_cast<uint8_t>(processing::resampler_dsp()));
    r.put(capture::requested_range());
    r.put(mode_code());
    r.put(static_cast<uint8_t>(std::strcmp(data_stream::output_name(), "tcp") == 0));
    portENTER_CRITICAL(&info_lock);
    const auto preset = shared.preset;
    portEXIT_CRITICAL(&info_lock);
    r.put(preset);
    return r;
}

Record band_record(const monitor::Status &status, uint8_t range_g)
{
    Record r;
    r.put(BAND_TAG);
    r.put(range_g);
    r.put(status.settings.learn_s);
    r.put(static_cast<uint8_t>(status.settings.fixed));
    r.put(status.settings.horizon_s);
    r.put(status.settings.quantile);
    r.put(status.band_basis);
    r.put(status.set_size);
    for (const auto &channel : status.channel) {
        r.put(channel.center);
        r.put(channel.spread);
        r.put(channel.lo);
        r.put(channel.hi);
    }
    return r;
}

bool read_record(const char *key, Record &record)
{
    size_t size = record.bytes.size();
    if (nvs_get_blob(handle, key, record.bytes.data(), &size) != ESP_OK) {
        return false;
    }
    record.size = size;
    return true;
}

bool write_record(const char *key, const Record &record)
{
    esp_err_t error = nvs_set_blob(handle, key, record.bytes.data(), record.size);
    if (error == ESP_OK) {
        error = nvs_commit(handle);
    }
    if (error != ESP_OK) {
        ESP_LOGW(TAG, "saving %s failed: %s", key, esp_err_to_name(error));
    }
    return error == ESP_OK;
}

void count(bool ok, uint32_t Info::*writes)
{
    portENTER_CRITICAL(&info_lock);
    if (ok) {
        ++(shared.*writes);
    } else {
        ++shared.errors;
    }
    portEXIT_CRITICAL(&info_lock);
}

void apply_settings(const Record &record)
{
    Reader in{record.bytes.data(), record.size};
    uint32_t tag = 0;
    monitor::Settings s{};
    uint8_t enabled = 0, drop = 0, fixed = 0, dma = 0, dsp = 0, range = 0, mode = 0, tcp = 0;
    uint32_t spectrum = 0;
    int32_t clock = 0;
    std::array<char, 16> preset{};
    const bool ok = in.get(tag) && (tag == SETTINGS_TAG || tag == SETTINGS_TAG_V1) &&
                    in.get(enabled) && in.get(s.k) && in.get(s.floor) && in.get(s.learn_s) &&
                    in.get(s.pre_s) && in.get(s.post_s) && in.get(s.max_s) &&
                    in.get(s.rhythm_threshold) && in.get(drop) && in.get(fixed) &&
                    in.get(s.horizon_s) && in.get(s.quantile) && in.get(spectrum) &&
                    in.get(clock) && in.get(dma) && in.get(dsp) && in.get(range) && in.get(mode) &&
                    (tag == SETTINGS_TAG_V1 || in.get(tcp)) && in.get(preset) && in.pos == in.size;
    if (!ok) {
        ESP_LOGW(TAG, "saved settings have an unknown layout, using defaults");
        return;
    }
    s.enabled = enabled != 0;
    s.drop = drop != 0;
    s.fixed = fixed != 0;
    preset.back() = '\0';
    // The same check as for a change. A refused value falls back to its default.
    static constexpr const char *MODES[] = {"raw", "monitor", "gsvmulti"};
    setup::Values values{range,
                         spectrum,
                         s,
                         clock,
                         dma != 0,
                         dsp != 0,
                         mode < 3 ? MODES[mode] : "",  // refused
                         tcp != 0 ? "tcp" : "usb"};
    const bool applied = setup::restore(values);
    if (std::strcmp(values.mode, "raw") != 0) {
        data_stream::control(std::strcmp(values.mode, "monitor") == 0
                                 ? data_stream::Command::monitor
                                 : data_stream::Command::gsvmulti);
    }
    if (std::strcmp(values.output, "tcp") == 0) {
        data_stream::control(data_stream::Command::tcp);
    }
    portENTER_CRITICAL(&info_lock);
    shared.preset = preset;
    shared.restored = true;
    portEXIT_CRITICAL(&info_lock);
    ESP_LOGI(TAG, "settings restored%s", applied ? "" : ", some values refused");
}

void queue_band(const Record &record)
{
    Reader in{record.bytes.data(), record.size};
    uint32_t tag = 0;
    uint8_t range = 0, fixed = 0;
    monitor::SavedBand band{};
    bool ok = in.get(tag) && tag == BAND_TAG && in.get(range) && in.get(band.learn_s) &&
              in.get(fixed) && in.get(band.horizon_s) && in.get(band.quantile) &&
              in.get(band.basis) && in.get(band.size);
    for (auto &channel : band.band) {
        ok = ok && in.get(channel);
    }
    ok = ok && in.pos == in.size && range == capture::requested_range();
    if (!ok) {
        ESP_LOGI(TAG, "saved band does not fit the settings, learning anew");
        return;
    }
    band.fixed = fixed != 0;
    monitor::restore_band(band);
    ESP_LOGI(TAG, "band queued for restore (basis %u windows)", static_cast<unsigned>(band.basis));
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

}  // namespace

esp_err_t init()
{
    esp_err_t error = nvs_flash_init();
    if (error == ESP_ERR_NVS_NO_FREE_PAGES || error == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        ESP_LOGW(TAG, "NVS layout changed, erasing it");
        ESP_RETURN_ON_ERROR(nvs_flash_erase(), TAG, "erase NVS");
        error = nvs_flash_init();
    }
    ESP_RETURN_ON_ERROR(error, TAG, "init NVS");
    ESP_RETURN_ON_ERROR(nvs_open(NAMESPACE, NVS_READWRITE, &handle), TAG, "open NVS");
    opened = true;
    return ESP_OK;
}

void apply_saved()
{
    if (!opened) {
        return;
    }
    Record settings;
    const bool has_settings = read_record(SETTINGS_KEY, settings);
    if (has_settings) {
        apply_settings(settings);
    }
    Record band;
    const bool has_band = read_record(BAND_KEY, band);
    if (has_band) {
        queue_band(band);
        saved_band = band;
    }
    // Compare against what the node runs now, so a refused value is saved corrected.
    portENTER_CRITICAL(&info_lock);
    saved_settings = has_settings ? settings : Record{};
    shared.settings_saved = has_settings;
    shared.band_saved = has_band;
    portEXIT_CRITICAL(&info_lock);
    refresh_nvs_stats();
}

void run(void *)
{
    Record pending;
    int64_t pending_since = 0;
    int64_t last_band_save = 0;
    bool band_saved_this_boot = false;
    while (true) {
        vTaskDelay(pdMS_TO_TICKS(1000));
        if (!opened) {
            continue;
        }
        const int64_t now = esp_timer_get_time();

        // Settings: save once they have been stable for a moment.
        const Record current = settings_record();
        if (current == saved_settings) {
            pending_since = 0;
        } else if (pending_since == 0 || !(current == pending)) {
            pending = current;
            pending_since = now;
        } else if (now - pending_since >= SETTINGS_DELAY_US) {
            const bool ok = write_record(SETTINGS_KEY, current);
            count(ok, &Info::settings_writes);
            if (ok) {
                portENTER_CRITICAL(&info_lock);
                saved_settings = current;
                shared.settings_saved = true;
                portEXIT_CRITICAL(&info_lock);
            }
            pending_since = 0;
            refresh_nvs_stats();
        }

        // Band: after the first window of this boot, when a restore had its chance.
        const monitor::Status status = monitor::status();
        if (status.window_count == 0) {
            continue;
        }
        const bool armed =
            status.phase == monitor::Phase::armed || status.phase == monitor::Phase::event;
        if (armed && status.set_size > 0) {
            const Record band = band_record(status, capture::snapshot().range_g);
            const bool due = !band_saved_this_boot ||
                             now - last_band_save >= int64_t{band_save_interval_s} * 1'000'000;
            if (!(band == saved_band) && due) {
                const bool ok = write_record(BAND_KEY, band);
                count(ok, &Info::band_writes);
                if (ok) {
                    saved_band = band;
                    band_saved_this_boot = true;
                    last_band_save = now;
                    portENTER_CRITICAL(&info_lock);
                    shared.band_saved = true;
                    shared.last_band_save_s = static_cast<uint32_t>(now / 1'000'000);
                    portEXIT_CRITICAL(&info_lock);
                }
                refresh_nvs_stats();
            }
        } else if (status.learned_windows == 0 && status.set_size == 0 && saved_band.size != 0) {
            // The baseline was reset, or the saved band did not fit: forget it.
            const esp_err_t error = nvs_erase_key(handle, BAND_KEY);
            if (error == ESP_OK || error == ESP_ERR_NVS_NOT_FOUND) {
                nvs_commit(handle);
                saved_band = Record{};
                portENTER_CRITICAL(&info_lock);
                shared.band_saved = false;
                portEXIT_CRITICAL(&info_lock);
            }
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
    const Record current = settings_record();
    portENTER_CRITICAL(&info_lock);
    const bool saved = shared.settings_saved && current == saved_settings;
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

esp_err_t forget()
{
    ESP_RETURN_ON_FALSE(opened, ESP_ERR_INVALID_STATE, TAG, "NVS not open");
    ESP_RETURN_ON_ERROR(nvs_erase_all(handle), TAG, "erase");
    ESP_RETURN_ON_ERROR(nvs_commit(handle), TAG, "commit");
    portENTER_CRITICAL(&info_lock);
    shared.settings_saved = false;
    shared.band_saved = false;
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
