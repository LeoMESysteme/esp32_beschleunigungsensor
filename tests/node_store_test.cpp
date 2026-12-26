// Host test of the store task (main/node_store.cpp) with simulated NVS: what it saves, when it
// saves and forgets the learned band, and what a restart restores. Every boot is a process of its
// own; the flash content goes from one to the next in a file.
#include "node_store.hpp"

#include <cassert>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <functional>
#include <iterator>
#include <map>
#include <string>
#include <string_view>
#include <vector>

#include "esp_timer.h"
#include "freertos/task.h"
#include "nvs_flash.h"
#include "scenarios.hpp"
#include "setup_changes.hpp"
#include "simulated_node.hpp"

// ---- Simulated NVS ------------------------------------------------------------------------

namespace {

using Bytes = std::vector<uint8_t>;
std::map<std::string, Bytes> flash;
esp_err_t init_error = ESP_OK;
bool writes_fail = false;
bool erases_fail = false;
int band_writes = 0;
int erase_tries = 0;

}  // namespace

esp_err_t nvs_flash_init()
{
    return init_error;
}
esp_err_t nvs_open(const char *, nvs_open_mode_t, nvs_handle_t *handle)
{
    *handle = 1;
    return ESP_OK;
}
esp_err_t nvs_get_blob(nvs_handle_t, const char *key, void *out, size_t *size)
{
    const auto found = flash.find(key);
    if (found == flash.end()) {
        return ESP_ERR_NVS_NOT_FOUND;
    }
    if (found->second.size() > *size) {
        return ESP_ERR_NVS_INVALID_LENGTH;
    }
    *size = found->second.size();
    std::memcpy(out, found->second.data(), *size);
    return ESP_OK;
}
esp_err_t nvs_set_blob(nvs_handle_t, const char *key, const void *data, size_t size)
{
    if (writes_fail) {
        return ESP_FAIL;
    }
    const auto *bytes = static_cast<const uint8_t *>(data);
    flash[key] = {bytes, bytes + size};
    band_writes += std::string_view(key) == "band" ? 1 : 0;
    return ESP_OK;
}
esp_err_t nvs_erase_key(nvs_handle_t, const char *key)
{
    ++erase_tries;
    if (erases_fail) {
        return ESP_FAIL;
    }
    return flash.erase(key) != 0 ? ESP_OK : ESP_ERR_NVS_NOT_FOUND;
}
esp_err_t nvs_erase_all(nvs_handle_t)
{
    flash.clear();
    return ESP_OK;
}
esp_err_t nvs_commit(nvs_handle_t)
{
    return ESP_OK;
}
esp_err_t nvs_get_stats(const char *, nvs_stats_t *stats)
{
    *stats = {flash.size(), 2016};
    return ESP_OK;
}

// ---- The node -----------------------------------------------------------------------------

namespace monitor {
uint32_t resets;
uint32_t reset_requests()
{
    return resets;
}
}  // namespace monitor

namespace {

using Steps = std::vector<std::function<void()>>;

// The store task: each step runs before one pass of the task, one second apart. The first pass
// begins after the first step.
void store_task(Steps steps)
{
    size_t at = 0;
    host_task::run_loop(node_store::run, nullptr, [&] {
        if (at == steps.size()) {
            host_task::stop();
        }
        host_time_us += 1'000'000;
        steps[at++]();
    });
    assert(at == steps.size());
}

void nothing() {}

void boot()
{
    node = fresh();
    node_store::init();
    node_store::apply_saved();
    assert(setup::ready());
}

// The monitor has learned a band and is armed. `center` tells one band from another.
void armed(float center)
{
    monitor::Status &status = node.status;
    status.phase = monitor::Phase::armed;
    status.settings = node.settings;
    status.resets = monitor::resets;
    status.window_count += 1;
    status.learned_windows = 3700;
    status.band_basis = 3700;
    status.set_size = 3600;
    for (auto &channel : status.channel) {
        channel.center = center;
        channel.spread = 0.1f;
        channel.lo = center - 0.2f;
        channel.hi = center + 0.2f;
        channel.run.longest = 7;
    }
    node.capture.has_session = true;
    node.capture.range_g = node.range_g;
}

// A baseline reset that the capture task has taken at a window: it learns anew.
void learning()
{
    node.status.phase = monitor::Phase::learning;
    node.status.resets = monitor::resets;
    node.status.window_count += 1;
    node.status.learned_windows = 1;
    node.status.set_size = 0;
}

bool band_in_flash()
{
    return flash.contains("band");
}

setup::Problem change(std::string_view key, setup::Value value)
{
    const setup::Change wanted{key, value};
    setup::Proposal proposal;
    proposal.changes = {&wanted, 1};
    return setup::change(proposal);
}

// ---- Settings and band over a restart -----------------------------------------------------

void saves_settings_and_band()
{
    boot();
    assert(node_store::info().boot == std::string_view("none") && !node_store::unsaved_changes());
    node.mode = "monitor";
    node.output = "tcp";
    assert(!change("monitor.k", 5.0));
    assert(node_store::unsaved_changes());
    store_task({nothing, [] { armed(1.0f); }, nothing});
    const node_store::Info info = node_store::info();
    assert(!node_store::unsaved_changes() && info.settings_writes == 1 && info.errors == 0);
    assert(node_store::wait_saved(setup::revision(), 0) == nullptr);
    assert(info.band_saved && info.band_writes == 1 && band_in_flash());
}

void restores_settings_and_band()
{
    boot();
    const node_store::Info info = node_store::info();
    assert(info.restored && info.boot == std::string_view("slots") && info.problem == nullptr);
    assert(node.settings.k == 5.0f);
    assert(node.mode == std::string_view("monitor") && node.output == std::string_view("tcp"));
    assert(setup::revision() == 1 && !node_store::unsaved_changes());
    const monitor::SavedBand &band = node.restored_band;
    assert(band.basis == 3700 && band.size == 3600);
    assert(band.band[0][0] == 1.0f && band.longest[8] == 7);
    // The same band in use is not written again.
    store_task({[] { armed(1.0f); }, nothing, nothing});
    assert(node_store::info().settings_writes == 0 && band_writes == 0);
}

// ---- Forgetting the band ------------------------------------------------------------------

void saves_a_band()
{
    boot();
    store_task({[] { armed(1.0f); }, nothing});
    assert(band_in_flash());
}

// A reset without a running capture: no window takes it, the band is gone from flash all the same.
void a_reset_erases_the_band_at_once()
{
    boot();
    assert(node.restored_band.basis != 0);
    store_task({
        nothing,
        [] { ++monitor::resets; },
        [] {
            assert(!band_in_flash() && !node_store::info().band_saved);
            assert(erase_tries == 1);
        },
        nothing,
    });
    assert(erase_tries == 1);
}

void nothing_to_restore_after_a_reset()
{
    boot();
    assert(node.restored_band.basis == 0 && !node_store::info().band_saved);
}

// The status still shows the old armed band until a window takes the reset. It must not go back
// into flash. The next learned band is saved at once, not after the 10 min of the last save.
void a_reset_during_a_capture()
{
    boot();
    store_task({
        [] { armed(1.0f); },
        [] {
            assert(band_writes == 1);
            ++monitor::resets;
        },
        [] { assert(!band_in_flash()); },
        [] { assert(!band_in_flash()); },
        [] { learning(); },
        [] {
            assert(!band_in_flash());
            armed(2.0f);
        },
        [] { assert(band_in_flash() && band_writes == 2); },
    });
}

// Flash that refuses the erase: it is tried every second and counted once, and it does not keep
// the node from saving the next band.
void a_failed_erase()
{
    boot();
    store_task({
        [] { armed(1.0f); },
        [] {
            erases_fail = true;
            ++monitor::resets;
        },
        nothing,
        nothing,
        [] {
            assert(erase_tries == 3 && band_in_flash() && node_store::info().errors == 1);
            armed(2.0f);
            host_time_us += int64_t{node_store::band_save_interval_s} * 1'000'000;
        },
        [] { assert(band_writes == 2); },
        [] {
            erases_fail = false;
            learning();
        },
        [] { assert(!band_in_flash() && !node_store::info().band_saved); },
    });
}

// ---- When a band is saved -----------------------------------------------------------------

void a_changing_band_is_saved_every_ten_minutes()
{
    boot();
    Steps steps{[] { armed(1.0f); }};
    for (int i = 0; i < 1300; ++i) {
        steps.push_back([i] { armed(1.0f + 0.001f * static_cast<float>(i)); });
    }
    store_task(steps);
    assert(band_writes == 3);
}

void only_an_armed_band_is_saved()
{
    boot();
    store_task({
        [] {
            armed(1.0f);
            node.status.phase = monitor::Phase::learning;
        },
        nothing,
        [] {
            armed(1.0f);
            node.status.window_count = 0;
        },
        nothing,
    });
    assert(band_writes == 0);
}

void a_band_waits_for_its_learned_runs()
{
    boot();
    store_task({
        [] {
            armed(1.0f);
            node.searching = true;
        },
        [] {
            assert(band_writes == 0);
            node.searching = false;
        },
        [] { assert(band_writes == 1); },
    });
}

// The band mixes two ranges after the change: a restart must not load it as a band of either.
void a_band_over_a_change_of_the_range()
{
    boot();
    store_task({
        [] { armed(1.0f); },
        [] {
            assert(band_writes == 1);
            node.range_g = 4;
            armed(2.0f);
        },
        [] {
            assert(node_store::info().band_problem == std::string_view("rangeChanged"));
            host_time_us += int64_t{node_store::band_save_interval_s} * 1'000'000;
        },
        [] {
            assert(band_writes == 1);
            ++monitor::resets;
            learning();
        },
        [] {
            assert(node_store::info().band_problem == nullptr);
            armed(3.0f);
        },
        [] { assert(band_writes == 2); },
    });
}

void saves_a_band_of_another_range()
{
    boot();
    store_task({[] { armed(1.0f); }, nothing});
    assert(!change("range_g", 8.0));
    store_task({nothing});
}

void a_band_of_another_range_stays_in_flash()
{
    boot();
    assert(node.range_g == 8 && node.restored_band.basis == 0 && band_in_flash());
    assert(node_store::info().band_problem != nullptr);
}

// ---- Flash problems -----------------------------------------------------------------------

void without_nvs_nothing_is_saved()
{
    init_error = ESP_ERR_NVS_NO_FREE_PAGES;
    boot();
    assert(!change("monitor.k", 5.0));
    store_task({[] { armed(1.0f); }, [] { ++monitor::resets; }, nothing});
    assert(flash.empty() && erase_tries == 0);
    assert(node_store::info().problem == std::string_view("nvsNoFreePages"));
    assert(node_store::wait_saved(setup::revision(), 0) == std::string_view("unavailable"));
}

// A failed save is reported and not repeated every second. The next change is saved.
void a_failed_save_of_the_settings()
{
    boot();
    writes_fail = true;
    assert(!change("monitor.k", 5.0));
    assert(node_store::wait_saved(setup::revision(), 0) == std::string_view("timeout"));
    store_task({
        nothing,
        nothing,
        [] {
            assert(node_store::info().errors == 1 && node_store::unsaved_changes());
            assert(node_store::wait_saved(setup::revision(), 0) != nullptr);
            writes_fail = false;
        },
        [] {
            assert(node_store::unsaved_changes());
            assert(!change("monitor.k", 6.0));
        },
        [] { assert(!node_store::unsaved_changes() && node_store::info().errors == 1); },
    });
}

void forget_empties_the_flash()
{
    boot();
    assert(!change("monitor.k", 5.0));
    store_task({[] { armed(1.0f); }, nothing});
    assert(!flash.empty());
    assert(node_store::forget() == ESP_OK && flash.empty());
    assert(node_store::unsaved_changes() && !node_store::info().band_saved);
}

// Each line: the boots of one node, in order.
const std::vector<std::vector<scenarios::Scenario>> NODES = {
    {{"saves_settings_and_band", saves_settings_and_band},
     {"restores_settings_and_band", restores_settings_and_band}},
    {{"saves_a_band", saves_a_band},
     {"a_reset_erases_the_band_at_once", a_reset_erases_the_band_at_once},
     {"nothing_to_restore_after_a_reset", nothing_to_restore_after_a_reset}},
    {{"a_reset_during_a_capture", a_reset_during_a_capture}},
    {{"a_failed_erase", a_failed_erase}},
    {{"a_changing_band_is_saved_every_ten_minutes", a_changing_band_is_saved_every_ten_minutes}},
    {{"only_an_armed_band_is_saved", only_an_armed_band_is_saved}},
    {{"a_band_waits_for_its_learned_runs", a_band_waits_for_its_learned_runs}},
    {{"a_band_over_a_change_of_the_range", a_band_over_a_change_of_the_range}},
    {{"saves_a_band_of_another_range", saves_a_band_of_another_range},
     {"a_band_of_another_range_stays_in_flash", a_band_of_another_range_stays_in_flash}},
    {{"without_nvs_nothing_is_saved", without_nvs_nothing_is_saved}},
    {{"a_failed_save_of_the_settings", a_failed_save_of_the_settings}},
    {{"forget_empties_the_flash", forget_empties_the_flash}},
};

void load(const std::string &path)
{
    std::ifstream in(path, std::ios::binary);
    std::string key;
    size_t size = 0;
    while (in >> key >> size) {
        in.get();
        Bytes bytes(size);
        in.read(reinterpret_cast<char *>(bytes.data()), static_cast<std::streamsize>(size));
        flash[key] = bytes;
    }
}

void save(const std::string &path)
{
    std::ofstream out(path, std::ios::binary);
    for (const auto &[key, bytes] : flash) {
        out << key << ' ' << bytes.size() << ' ';
        out.write(reinterpret_cast<const char *>(bytes.data()),
                  static_cast<std::streamsize>(bytes.size()));
    }
}

}  // namespace

// Without arguments: all nodes. With a boot and a flash file: that boot.
int main(int argc, char **argv)
{
    if (argc == 3) {
        for (const auto &boots : NODES) {
            for (const auto &one : boots) {
                if (std::string_view(argv[1]) == one.name) {
                    load(argv[2]);
                    one.run();
                    save(argv[2]);
                    return 0;
                }
            }
        }
        return 2;
    }
    const std::string file = std::string(argv[0]) + ".flash";
    int failed = 0;
    for (const auto &boots : NODES) {
        std::filesystem::remove(file);
        for (const auto &one : boots) {
            if (!scenarios::run_again(argv[0], std::string(one.name) + " \"" + file + "\"")) {
                std::printf("failed: %s\n", one.name);
                ++failed;
                break;  // the next boot needs the flash of this one
            }
        }
    }
    std::filesystem::remove(file);
    return failed == 0 ? 0 : 1;
}
