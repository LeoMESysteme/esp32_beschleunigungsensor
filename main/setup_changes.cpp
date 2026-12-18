#include "setup_changes.hpp"

#include <algorithm>
#include <atomic>
#include <cstring>
#include <mutex>

#include "node_store.hpp"
#include "processing.hpp"

namespace setup {
namespace {

std::mutex change_lock;
// Written under change_lock.
std::atomic<uint32_t> config_revision{0};
std::atomic<bool> restored{false};
std::array<char, 16> last_preset{};

// Only the SPI setup can still be refused, when a capture started after the check. It goes
// first, so nothing else is written then.
bool write(const Values &from, const Values &to)
{
    if ((from.spi_clock_hz != to.spi_clock_hz || from.spi_dma != to.spi_dma) &&
        !capture::set_spi(to.spi_clock_hz, to.spi_dma)) {
        return false;
    }
    if (from.range_g != to.range_g) {
        capture::set_range(to.range_g);
    }
    if (from.spectrum_interval_s != to.spectrum_interval_s) {
        processing::set_spectrum_interval(to.spectrum_interval_s);
    }
    if (from.resampler_dsp != to.resampler_dsp) {
        processing::set_resampler_dsp(to.resampler_dsp);
    }
    if (!(from.monitor == to.monitor)) {
        monitor::set_settings(to.monitor);
    }
    return true;
}

bool same(const Values &a, const Values &b)
{
    for (const Field &field : all_fields()) {
        if (!(field.get(a) == field.get(b))) {
            return false;
        }
    }
    return true;
}

// Under change_lock.
void next_revision()
{
    config_revision.store(config_revision.load(std::memory_order_relaxed) + 1,
                          std::memory_order_release);
    node_store::request_save();
}

void remember_preset(std::string_view name)
{
    last_preset = {};
    name.copy(last_preset.data(), std::min(name.size(), last_preset.size() - 1));
}

}  // namespace

Values requested()
{
    const capture::SpiSettings spi = capture::spi_settings();
    return {capture::requested_range(),
            processing::requested_spectrum_interval(),
            monitor::settings(),
            spi.clock_hz,
            spi.dma,
            processing::resampler_dsp(),
            data_stream::mode_name(),
            data_stream::output_name()};
}

SetPoint set_point()
{
    const std::lock_guard guard(change_lock);
    return {requested(), last_preset, config_revision.load(std::memory_order_relaxed)};
}

uint32_t revision()
{
    return config_revision.load(std::memory_order_acquire);
}

bool ready()
{
    return restored.load(std::memory_order_acquire);
}

Problem change(const Proposal &proposal)
{
    const std::lock_guard guard(change_lock);
    if (!ready()) {
        const std::string_view key = proposal.changes.empty() ? "preset" : proposal.changes[0].key;
        return {Error::busy, key, find_field(key), "restoring"};
    }
    const Values current = requested();
    Values candidate{};
    const Conditions now = conditions(capture::snapshot().sensor_id, capture::state());
    const Problem problem = propose(current, proposal.preset, proposal.changes, now, candidate);
    if (problem) {
        return problem;
    }
    for (const char *key : {"data.mode", "data.output"}) {
        const Field *field = find_field(key);
        if (!(field->get(current) == field->get(candidate))) {
            return {Error::read_only, key, field, nullptr};
        }
    }
    const bool new_preset =
        proposal.preset != nullptr && std::strcmp(last_preset.data(), proposal.preset->name) != 0;
    if (same(current, candidate) && !new_preset) {
        return {};  // nothing changes: no revision, no write
    }
    if (!write(current, candidate)) {
        const Field *field = find_field("sensor.spi_clock_hz");
        return {Error::busy, field->key, field, nullptr};
    }
    if (proposal.preset != nullptr) {
        remember_preset(proposal.preset->name);
        node_store::set_preset(proposal.preset->name);
    }
    next_revision();
    return {};
}

const char *change_connection(data_stream::Command command)
{
    if (!ready()) {
        return "busy restoring the saved settings, try again";
    }
    // The data stream task may itself wait for change_lock, so the lock is not held while it
    // runs the command. Only the shell changes the connection.
    const Values before = requested();
    const char *reply = data_stream::control(command);
    const std::lock_guard guard(change_lock);
    const Values after = requested();
    if (std::strcmp(before.mode, after.mode) != 0 ||
        std::strcmp(before.output, after.output) != 0) {
        next_revision();
    }
    return reply;
}

bool restore(Values &values)
{
    const std::lock_guard guard(change_lock);
    const bool complete = repair(values);
    return write(requested(), values) && complete;
}

void finish_restore(uint32_t revision, std::string_view preset, const Values &saved)
{
    const std::lock_guard guard(change_lock);
    remember_preset(preset);
    config_revision.store(revision, std::memory_order_release);
    if (!same(requested(), saved)) {
        next_revision();
    }
    restored.store(true, std::memory_order_release);
}

}  // namespace setup
