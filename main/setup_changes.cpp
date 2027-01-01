#include "setup_changes.hpp"

#include <algorithm>
#include <atomic>
#include <cstring>
#include <optional>

#include "node_store.hpp"
#include "processing.hpp"

namespace setup {
namespace {

std::mutex change_lock;
// Taken before change_lock. One change of mode and output at a time, because change_lock is free
// while the data stream task carries it out. Another setting may change meanwhile.
std::mutex connection_lock;
// Written under change_lock.
std::atomic<uint32_t> config_revision{0};
std::atomic<uint32_t> revision_in_use{0};
std::atomic<bool> restored{false};
std::atomic<bool> autonomous_on_boot{false};
std::atomic<bool> restored_autostart{false};
std::array<char, 16> last_preset{};
// The apply request that made config_revision, "" when another path made it.
RequestId revision_request{};
uint32_t revision_request_crc = 0;

// The last apply request, for its repetition. From flash after a restart, when it made the saved
// revision: its effect is not known then.
struct Applied {
    RequestId id;
    uint32_t crc;
    uint32_t revision;
    Effect effect;
    bool effect_known;
};
Applied last_applied{};

// The complete candidate that waits for the capture task, under change_lock. stage_effect is the
// boundary it waits for, fixed when nothing waits. Atomic, so the window hook reads it without
// the lock.
bool staged = false;
Values stage{};
std::atomic<Effect> stage_effect{Effect::fixed};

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
    autonomous_on_boot.store(to.autonomous_on_boot, std::memory_order_relaxed);
    return true;
}

// The latest boundary at which a value of `to` differs from `from`, fixed when none does.
Effect latest(const Values &from, const Values &to)
{
    Effect effect = Effect::fixed;
    for (const Field &field : all_fields()) {
        if (!(field.get(from) == field.get(to))) {
            effect = std::max(effect, field.effect);
        }
    }
    return effect;
}

bool same(const Values &a, const Values &b)
{
    return latest(a, b) == Effect::fixed;
}

// Under change_lock.
Values set_values()
{
    return staged ? stage : requested();
}

// Under change_lock. Requests the complete candidate. During a capture it waits for the capture
// task, which activates it as a whole. Without a capture the next one takes all of it, so it is
// handed over at once. False when the SPI setup was refused: nothing changed then.
bool hand_over(const Values &candidate, bool capturing)
{
    Values held = requested();
    if (capturing) {
        // This preference changes now, even while other values wait for a capture boundary.
        autonomous_on_boot.store(candidate.autonomous_on_boot, std::memory_order_relaxed);
        held.autonomous_on_boot = candidate.autonomous_on_boot;
        // A spi_* change is refused during a capture, so the stage never holds one.
        const Effect needed = latest(held, candidate);
        staged = needed != Effect::fixed;
        stage = candidate;
        stage_effect.store(needed, std::memory_order_release);
        return true;
    }
    if (!write(held, candidate)) {
        return false;
    }
    staged = false;
    stage_effect.store(Effect::fixed, std::memory_order_release);
    return true;
}

// Under change_lock. Nothing waits: the capture uses every value of configRev.
void latch_revision()
{
    if (!staged) {
        revision_in_use.store(config_revision.load(std::memory_order_relaxed),
                              std::memory_order_release);
    }
}

// Under change_lock, by the capture task.
void activate_stage()
{
    if (staged && write(requested(), stage)) {
        staged = false;
        stage_effect.store(Effect::fixed, std::memory_order_release);
    }
    latch_revision();
}

// Under change_lock. `request` made the revision, "" for another path.
void next_revision(std::string_view request = {}, uint32_t crc = 0)
{
    revision_request = {};
    request.copy(revision_request.data(), std::min(request.size(), request_id_bytes));
    revision_request_crc = crc;
    config_revision.store(config_revision.load(std::memory_order_relaxed) + 1,
                          std::memory_order_release);
    if (capture::session_active(capture::state())) {
        latch_revision();  // a change that waits for nothing, for example back to the values in use
    }
    node_store::request_save();
}

void remember_preset(std::string_view name)
{
    last_preset = {};
    name.copy(last_preset.data(), std::min(name.size(), last_preset.size() - 1));
}

RequestId id_of(std::string_view text)
{
    RequestId id{};
    text.copy(id.data(), std::min(text.size(), request_id_bytes));
    return id;
}

// Under change_lock. Checks the proposal against the set values. Returns the number of problems.
size_t check(const Proposal &proposal, Values &candidate, bool &capturing,
             std::span<Problem> problems)
{
    const Values current = set_values();
    const Conditions now = conditions(capture::snapshot().sensor_id, capture::state());
    capturing = now.capturing;
    size_t count =
        propose(current, proposal.preset, proposal.changes, now, candidate, problems, all_fields());
    for (const char *key : {"data.mode", "data.output"}) {
        const Field *field = find_field(key);
        if (count < problems.size() && !(field->get(current) == field->get(candidate))) {
            problems[count++] = {Error::read_only, key, field, nullptr};
        }
    }
    return count;
}

bool new_preset(const Proposal &proposal)
{
    return proposal.preset != nullptr &&
           std::strcmp(last_preset.data(), proposal.preset->name) != 0;
}

// Under change_lock. The answer to an apply request that needs no check of its settings: still
// restoring, a repetition or an outdated revision. nullopt when the request goes on.
std::optional<ApplyResult> answer(const ApplyRequest &request, std::span<Problem> problems)
{
    using Status = ApplyResult::Status;
    const uint32_t current_revision = config_revision.load(std::memory_order_relaxed);
    ApplyResult result{Status::refused, current_revision, Effect::fixed, true, 0};
    if (!ready()) {
        const Proposal &proposal = request.proposal;
        const std::string_view key = proposal.changes.empty() ? "preset" : proposal.changes[0].key;
        if (!problems.empty()) {
            problems[0] = {Error::busy, key, find_field(key), "restoring"};
            result.problem_count = 1;
        }
        return result;
    }
    // A repetition first: its baseRev is older than configRev once it was applied.
    if (last_applied.id[0] != '\0' && std::string_view(last_applied.id.data()) == request.id) {
        if (last_applied.crc != request.crc) {
            result.status = Status::reused;
            return result;
        }
        result = {Status::repeated, last_applied.revision, last_applied.effect,
                  last_applied.effect_known, 0};
        return result;
    }
    if (request.base_revision != current_revision) {
        result.status = Status::stale;
        return result;
    }
    return std::nullopt;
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
            data_stream::output_name(),
            autonomous_on_boot.load(std::memory_order_relaxed)};
}

SetPoint set_point()
{
    const std::lock_guard guard(change_lock);
    return {set_values(), last_preset, config_revision.load(std::memory_order_relaxed),
            revision_request, revision_request_crc};
}

uint32_t revision()
{
    return config_revision.load(std::memory_order_acquire);
}

uint32_t active_revision()
{
    return revision_in_use.load(std::memory_order_acquire);
}

bool ready()
{
    return restored.load(std::memory_order_acquire);
}

bool boot_autonomous()
{
    return restored_autostart.load(std::memory_order_relaxed);
}

Effect waiting()
{
    return stage_effect.load(std::memory_order_acquire);
}

Effect change_effect(const Values &set, const Values &held, const Values &candidate)
{
    const Effect own = latest(set, candidate);
    // Back to the values in use waits for nothing.
    return own <= Effect::now ? own : std::max(Effect::now, latest(held, candidate));
}

Problem change(const Proposal &proposal)
{
    const std::lock_guard guard(change_lock);
    if (!ready()) {
        const std::string_view key = proposal.changes.empty() ? "preset" : proposal.changes[0].key;
        return {Error::busy, key, find_field(key), "restoring"};
    }
    const Values current = set_values();
    Values candidate{};
    bool capturing = false;
    Problem problem;
    if (check(proposal, candidate, capturing, {&problem, 1}) != 0) {
        return problem;
    }
    if (same(current, candidate) && !new_preset(proposal)) {
        return {};  // nothing changes: no revision, no write
    }
    if (!hand_over(candidate, capturing)) {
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

ApplyResult apply(const ApplyRequest &request, std::span<Problem> problems, Values &candidate)
{
    using Status = ApplyResult::Status;
    const std::lock_guard guard(change_lock);
    if (const auto answered = answer(request, problems)) {
        return *answered;
    }
    ApplyResult result{Status::refused, config_revision.load(std::memory_order_relaxed),
                       Effect::fixed, true, 0};
    const Values current = set_values();
    bool capturing = false;
    result.problem_count = check(request.proposal, candidate, capturing, problems);
    if (result.problem_count != 0) {
        return result;
    }
    result.effect = change_effect(current, requested(), candidate);
    const bool changes = !same(current, candidate) || new_preset(request.proposal);
    if (changes && !hand_over(candidate, capturing)) {
        const Field *field = find_field("sensor.spi_clock_hz");
        if (!problems.empty()) {
            problems[0] = {Error::busy, field->key, field, nullptr};
            result.problem_count = 1;
        }
        return result;
    }
    if (changes) {
        if (request.proposal.preset != nullptr) {
            remember_preset(request.proposal.preset->name);
            node_store::set_preset(request.proposal.preset->name);
        }
        next_revision(request.id, request.crc);
    }
    result.status = Status::applied;
    result.revision = config_revision.load(std::memory_order_relaxed);
    // Also a request that changed nothing gets its answer again.
    last_applied = {id_of(request.id), request.crc, result.revision, result.effect, true};
    return result;
}

ApplyResult apply_connection(const ApplyRequest &request, std::span<Problem> problems,
                             Values &candidate)
{
    using Status = ApplyResult::Status;
    const std::lock_guard one_at_a_time(connection_lock);
    std::unique_lock lock(change_lock);
    if (const auto answered = answer(request, problems)) {
        return *answered;
    }
    ApplyResult result{Status::refused, config_revision.load(std::memory_order_relaxed),
                       Effect::fixed, true, 0};
    const Values current = set_values();
    result.problem_count =
        propose(current, nullptr, request.proposal.changes,
                conditions(capture::snapshot().sensor_id, capture::state()), candidate, problems);
    for (const Change &change : request.proposal.changes) {
        const Field *field = find_field(change.key);
        if (field != nullptr && !change.key.starts_with("data.") &&
            result.problem_count < problems.size()) {
            problems[result.problem_count++] = {Error::read_only, change.key, field, nullptr};
        }
    }
    if (result.problem_count != 0) {
        return result;
    }
    // As in change_connection(): the data stream task may itself wait for change_lock.
    lock.unlock();
    const char *reason = data_stream::connect(candidate.mode, candidate.output);
    lock.lock();
    if (reason != nullptr) {
        const Field *field = find_field(
            std::string_view(candidate.mode) != current.mode ? "data.mode" : "data.output");
        if (!problems.empty()) {
            problems[0] = {Error::busy, field->key, field, reason};
            result.problem_count = 1;
        }
        return result;
    }
    if (!same(current, candidate)) {
        if (staged) {
            stage.mode = candidate.mode;
            stage.output = candidate.output;
        }
        result.effect = Effect::now;
        next_revision(request.id, request.crc);
    }
    result.status = Status::applied;
    result.revision = config_revision.load(std::memory_order_relaxed);
    last_applied = {id_of(request.id), request.crc, result.revision, result.effect, true};
    return result;
}

const char *change_connection(data_stream::Command command)
{
    if (!ready()) {
        return "busy restoring the saved settings, try again";
    }
    // The data stream task may itself wait for change_lock, so the lock is not held while it
    // runs the command.
    const std::lock_guard one_at_a_time(connection_lock);
    const Values before = requested();
    const char *reply = data_stream::control(command);
    const std::lock_guard guard(change_lock);
    const Values after = requested();
    if (std::strcmp(before.mode, after.mode) != 0 ||
        std::strcmp(before.output, after.output) != 0) {
        if (staged) {
            stage.mode = after.mode;
            stage.output = after.output;
        }
        next_revision();
    }
    return reply;
}

std::unique_lock<std::mutex> start_capture()
{
    std::unique_lock lock(change_lock);
    activate_stage();
    return lock;
}

void window_boundary()
{
    if (stage_effect.load(std::memory_order_acquire) != Effect::next_window) {
        return;
    }
    // A change that holds the lock now is taken at the next window.
    const std::unique_lock lock(change_lock, std::try_to_lock);
    if (lock && stage_effect.load(std::memory_order_relaxed) == Effect::next_window) {
        activate_stage();
    }
}

bool restore(Values &values)
{
    const std::lock_guard guard(change_lock);
    const bool complete = repair(values);
    return write(requested(), values) && complete;
}

void finish_restore(uint32_t revision, std::string_view preset, const Values &saved,
                    std::string_view request, uint32_t request_crc)
{
    const std::lock_guard guard(change_lock);
    remember_preset(preset);
    staged = false;
    stage_effect.store(Effect::fixed, std::memory_order_release);
    config_revision.store(revision, std::memory_order_release);
    revision_in_use.store(0, std::memory_order_release);
    revision_request = id_of(request);
    revision_request_crc = request.empty() ? 0 : request_crc;
    last_applied = {};
    if (!request.empty()) {
        last_applied = {id_of(request), request_crc, revision, Effect::fixed, false};
    }
    if (!same(requested(), saved)) {
        next_revision();
    }
    restored_autostart.store(autonomous_on_boot.load(std::memory_order_relaxed),
                             std::memory_order_relaxed);
    restored.store(true, std::memory_order_release);
}

}  // namespace setup
