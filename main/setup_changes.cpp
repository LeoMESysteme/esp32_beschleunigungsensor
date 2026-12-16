#include "setup_changes.hpp"

#include <mutex>

#include "data_stream.hpp"
#include "node_store.hpp"
#include "processing.hpp"

namespace setup {
namespace {

std::mutex change_lock;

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

Problem change(const Proposal &proposal)
{
    const std::lock_guard guard(change_lock);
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
    if (!write(current, candidate)) {
        const Field *field = find_field("sensor.spi_clock_hz");
        return {Error::busy, field->key, field, nullptr};
    }
    if (proposal.preset != nullptr) {
        node_store::set_preset(proposal.preset->name);
    }
    return {};
}

bool restore(Values &values)
{
    const std::lock_guard guard(change_lock);
    const bool complete = repair(values);
    return write(requested(), values) && complete;
}

}  // namespace setup
