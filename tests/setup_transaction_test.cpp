// Host test of the settings storage with a simulated NVS. Whatever happens while settings are
// saved, a restart finds either the complete old or the complete new settings: a restart after
// every single storage step, a full flash, damaged records and writes with an unclear result.
// It also covers the one-time migration of node/settings of older firmware and the check of a
// saved band.
#include <algorithm>
#include <cassert>
#include <cmath>
#include <cstring>
#include <iostream>
#include <limits>
#include <map>
#include <optional>
#include <string>
#include <vector>

#include "iis3dwb.hpp"
#include "presets.hpp"
#include "processing.hpp"
#include "settings_slots.hpp"
#include "stored_settings.hpp"

using settings_slots::Key;
using settings_slots::Loaded;
using settings_slots::Read;
using settings_slots::Record;
using settings_slots::Saved;
using settings_slots::Store;

// The running node is not part of this test. presets.cpp needs these to link.
namespace monitor {
Settings default_settings()
{
    return presets::find("machine", 7)->monitor;
}
Settings settings()
{
    return default_settings();
}
}  // namespace monitor
namespace processing {
uint32_t requested_spectrum_interval()
{
    return default_spectrum_interval_s;
}
}  // namespace processing
namespace capture {
uint8_t requested_range()
{
    return iis3dwb::default_range_g;
}
}  // namespace capture

namespace {

// ---- Simulated NVS ----------------------------------------------------------------------

enum class Fault : uint8_t {
    none,
    cut_before,    // power fails before the step: the write does not happen
    cut_after,     // power fails after the write, before the caller sees the result
    cut_torn,      // power fails during the write: a damaged value remains
    full,          // the write fails, nothing changes
    unclear,       // the value is written, but the write reports an error
    unclear_torn,  // a damaged value is written and the write reports an error
    silent_torn,   // a damaged value is written and the write reports success
};

struct Nvs final : settings_slots::Backend {
    std::map<Key, std::vector<uint8_t>> data;
    int step = 0;         // storage steps since the last arm()
    int fault_step = -1;  // the step the fault hits
    Fault fault = Fault::none;
    bool off = false;  // the power is gone: nothing happens any more
    int writes = 0;    // writes that reached the flash

    void arm(int at, Fault kind)
    {
        step = 0;
        fault_step = at;
        fault = kind;
        off = false;
    }

    void restart()
    {
        fault = Fault::none;
        fault_step = -1;
        off = false;
    }

    // A value cut short with garbage at the end, as a write that did not finish.
    static std::vector<uint8_t> torn(std::span<const uint8_t> bytes)
    {
        std::vector<uint8_t> result(bytes.begin(), bytes.begin() + bytes.size() / 2);
        result.resize(bytes.size(), 0xA5);
        return result;
    }

    Read read(Key key, std::span<uint8_t> out, size_t &size) override
    {
        const int now = step++;
        if (off) {
            return Read::failed;
        }
        if (now == fault_step && fault >= Fault::cut_before && fault <= Fault::cut_torn) {
            off = true;  // a read has no side effect: all cut kinds are the same here
            return Read::failed;
        }
        const auto found = data.find(key);
        if (found == data.end()) {
            return Read::missing;
        }
        if (found->second.size() > out.size()) {
            return Read::failed;
        }
        std::memcpy(out.data(), found->second.data(), found->second.size());
        size = found->second.size();
        return Read::found;
    }

    bool write(Key key, std::span<const uint8_t> bytes) override
    {
        const int now = step++;
        if (off) {
            return false;
        }
        const Fault active = now == fault_step ? fault : Fault::none;
        switch (active) {
            case Fault::cut_before:
                off = true;
                return false;
            case Fault::cut_after:
                store(key, {bytes.begin(), bytes.end()});
                off = true;
                return false;
            case Fault::cut_torn:
                store(key, torn(bytes));
                off = true;
                return false;
            case Fault::full:
                return false;
            case Fault::unclear:
                store(key, {bytes.begin(), bytes.end()});
                return false;
            case Fault::unclear_torn:
                store(key, torn(bytes));
                return false;
            case Fault::silent_torn:
                store(key, torn(bytes));
                return true;
            case Fault::none:
                break;
        }
        store(key, {bytes.begin(), bytes.end()});
        return true;
    }

    void store(Key key, std::vector<uint8_t> bytes)
    {
        ++writes;
        data[key] = std::move(bytes);
    }
};

Record record(uint32_t revision, const std::string &content, const char *request = "")
{
    Record result;
    result.revision = revision;
    std::strncpy(result.request_id.data(), request, settings_slots::request_id_bytes);
    result.request_crc = request[0] != '\0'
                             ? settings_slots::crc32({reinterpret_cast<const uint8_t *>(request),
                                                      std::strlen(request)})
                             : 0;
    result.size = static_cast<uint16_t>(content.size());
    std::memcpy(result.payload.data(), content.data(), content.size());
    return result;
}

// What a restart finds.
std::optional<Record> after_restart(Nvs &nvs)
{
    nvs.restart();
    Store store(nvs);
    const Loaded loaded = store.load();
    if (loaded != Loaded::ok && loaded != Loaded::fallback) {
        return std::nullopt;
    }
    return store.record();
}

bool same(const std::optional<Record> &a, const std::optional<Record> &b)
{
    return a.has_value() == b.has_value() && (!a || *a == *b);
}

// ---- Slots ------------------------------------------------------------------------------

void saving_and_loading()
{
    Nvs nvs;
    Store store(nvs);
    assert(store.load() == Loaded::empty);
    assert(store.save(record(1, "first")) == Saved::written);
    assert(store.active() == 0);
    assert(store.save(record(2, "second", "q102")) == Saved::written);
    assert(store.active() == 1);
    assert(nvs.writes == 4);  // a slot and the selection per save

    Store again(nvs);
    assert(again.load() == Loaded::ok);
    assert(again.record() == record(2, "second", "q102"));
    assert(std::string(again.record().request_id.data()) == "q102");

    // Equal records write nothing.
    assert(again.save(record(2, "second", "q102")) == Saved::unchanged);
    assert(nvs.writes == 4);
    assert(again.save(record(3, std::string(settings_slots::max_payload + 1, 'x'))) ==
           Saved::too_large);
    assert(again.save(record(3, std::string(settings_slots::max_payload, 'x'))) == Saved::written);
    assert(after_restart(nvs)->revision == 3);
}

// Steps of one save: write slot, read it back, write selection, read it back.
constexpr int SAVE_STEPS = 4;

// Every single step of a save cut by a power failure, of every kind, from several start
// states: the restart finds the old or the new record, and the next save works.
void a_restart_after_every_step_keeps_old_or_new()
{
    const std::vector<std::vector<Record>> histories = {
        {},                                      // first save ever
        {record(5, "old")},                      // slot a active
        {record(5, "older"), record(6, "old")},  // slot b active
    };
    int cases = 0;
    for (const auto &history : histories) {
        for (int at = 0; at < SAVE_STEPS; ++at) {
            for (Fault fault : {Fault::cut_before, Fault::cut_after, Fault::cut_torn}) {
                Nvs nvs;
                Store store(nvs);
                store.load();
                for (const Record &earlier : history) {
                    assert(store.save(earlier) == Saved::written);
                }
                const std::optional<Record> old =
                    history.empty() ? std::nullopt : std::optional(history.back());
                const Record next = record(old ? old->revision + 1 : 1, "new", "q7");
                nvs.arm(at, fault);
                store.save(next);
                const std::optional<Record> found = after_restart(nvs);
                if (!same(found, old) && !same(found, next)) {
                    std::cerr << "step " << at << " fault " << int(fault) << " history "
                              << history.size() << ": neither old nor new\n";
                    assert(false);
                }
                // A cut after the selection was written is the new record.
                if (at >= 2 && fault == Fault::cut_after) {
                    assert(same(found, next));
                }

                // The node starts again and saves the next change, which is cut as well.
                Store restarted(nvs);
                restarted.load();
                const Record after = record(next.revision + 1, "after");
                nvs.arm(at, fault);
                restarted.save(after);
                const std::optional<Record> second = after_restart(nvs);
                assert(same(second, found) || same(second, after));

                // And then a save without a fault succeeds.
                Store third(nvs);
                third.load();
                assert(third.save(record(next.revision + 2, "last")) == Saved::written);
                assert(same(after_restart(nvs), record(next.revision + 2, "last")));
                ++cases;
            }
        }
    }
    assert(cases == 3 * SAVE_STEPS * 3);
}

// Without a restart, the result of save() says what a restart will find.
void the_result_tells_what_a_restart_finds()
{
    for (int at = 0; at < SAVE_STEPS; ++at) {
        for (Fault fault : {Fault::full, Fault::unclear, Fault::unclear_torn, Fault::silent_torn}) {
            Nvs nvs;
            Store store(nvs);
            store.load();
            const Record old = record(3, "old");
            assert(store.save(old) == Saved::written);
            const Record next = record(4, "new");
            nvs.arm(at, fault);
            const Saved saved = store.save(next);
            const std::optional<Record> found = after_restart(nvs);
            assert(same(found, old) || same(found, next));
            assert((saved == Saved::written) == same(found, next));
            // The store in RAM agrees with the flash, so the next save goes to the right slot.
            assert(store.record() == *found);
            assert(store.save(record(5, "next")) == Saved::written);
            assert(same(after_restart(nvs), record(5, "next")));
        }
    }

    // A write that reports success but stores something else is found by reading it back.
    {
        Nvs nvs;
        Store store(nvs);
        store.load();
        store.save(record(1, "old"));
        nvs.arm(0, Fault::silent_torn);
        assert(store.save(record(2, "new")) == Saved::verify_failed);
        assert(same(after_restart(nvs), record(1, "old")));
    }

    // A full flash reports the failure and keeps the old record.
    Nvs nvs;
    Store store(nvs);
    store.load();
    store.save(record(1, "old"));
    nvs.arm(0, Fault::full);
    assert(store.save(record(2, "new")) == Saved::write_failed);
    nvs.arm(2, Fault::full);
    assert(store.save(record(2, "new")) == Saved::select_failed);
    assert(same(after_restart(nvs), record(1, "old")));

    // The selection was written although the write reported an error: the new record is
    // active, and the store says so after reading the selection again.
    nvs.arm(2, Fault::unclear);
    assert(store.save(record(2, "new")) == Saved::written);
    assert(store.loaded() == Loaded::ok);
}

void flip(Nvs &nvs, Key key, size_t at)
{
    nvs.data[key][at] ^= 0x10;
}

// Gives a record the layout number `found` with a matching checksum, as newer firmware would.
void relayout(Nvs &nvs, Key key, uint8_t found)
{
    std::vector<uint8_t> &value = nvs.data[key];
    value[4] = found;
    const uint32_t crc = settings_slots::crc32({value.data(), value.size() - 4});
    std::memcpy(value.data() + value.size() - 4, &crc, 4);
}

void damaged_records_are_found_and_kept()
{
    Nvs nvs;
    Store store(nvs);
    store.load();
    store.save(record(1, "one"));  // slot a
    store.save(record(2, "two"));  // slot b, selected

    // A damaged selection: the newest complete slot.
    Nvs damaged = nvs;
    flip(damaged, Key::marker, 9);
    Store a(damaged);
    assert(a.load() == Loaded::fallback && a.record().revision == 2);

    // The selected slot is damaged: the other complete slot, the old record.
    damaged = nvs;
    flip(damaged, Key::slot_b, 30);
    Store b(damaged);
    assert(b.load() == Loaded::fallback && b.record().revision == 1);
    // The next save goes to the damaged slot and leaves the valid one as it was.
    assert(b.save(record(3, "three")) == Saved::written);
    assert(after_restart(damaged)->revision == 3);
    assert(damaged.data[Key::slot_a] == nvs.data[Key::slot_a]);

    // Nothing valid: reported, kept and not overwritten.
    damaged = nvs;
    flip(damaged, Key::slot_a, 20);
    flip(damaged, Key::slot_b, 20);
    const auto before = damaged.data;
    Store c(damaged);
    assert(c.load() == Loaded::unreadable);
    assert(c.save(record(3, "three")) == Saved::blocked);
    assert(damaged.data == before);

    // A slot and a selection that cannot be read at all.
    damaged = nvs;
    damaged.data[Key::slot_b].resize(settings_slots::slot_bytes + 8);
    Store d(damaged);
    assert(d.load() == Loaded::fallback && d.record().revision == 1);

    // Every single damaged byte of the selected slot is noticed.
    for (size_t at = 0; at < nvs.data[Key::slot_b].size(); ++at) {
        damaged = nvs;
        flip(damaged, Key::slot_b, at);
        Store e(damaged);
        assert(e.load() == Loaded::fallback && e.record().revision == 1);
    }
    for (size_t at = 0; at < nvs.data[Key::marker].size(); ++at) {
        damaged = nvs;
        flip(damaged, Key::marker, at);
        Store e(damaged);
        assert(e.load() == Loaded::fallback && e.record().revision == 2);
    }

    // A newer layout: reported, kept and not overwritten.
    for (Key key : {Key::marker, Key::slot_b}) {
        damaged = nvs;
        relayout(damaged, key, 2);
        const auto kept = damaged.data;
        Store f(damaged);
        assert(f.load() == Loaded::newer);
        assert(f.save(record(3, "three")) == Saved::blocked);
        assert(damaged.data == kept);
    }

    // A damaged first slot without a selection is a first save that was cut off.
    Nvs first;
    first.data[Key::slot_a] = Nvs::torn(nvs.data[Key::slot_a]);
    Store g(first);
    assert(g.load() == Loaded::empty);
    assert(g.save(record(1, "one")) == Saved::written);
}

// ---- Settings records -------------------------------------------------------------------

std::vector<uint8_t> bytes(std::span<const uint8_t> in)
{
    return {in.begin(), in.end()};
}

template <typename T>
void put(std::vector<uint8_t> &out, const T &value)
{
    const auto *at = reinterpret_cast<const uint8_t *>(&value);
    out.insert(out.end(), at, at + sizeof(T));
}

// node/settings as firmware 0203e07 and older wrote it, packed here by hand.
std::vector<uint8_t> legacy(uint32_t format, const setup::Values &v, const char *preset)
{
    std::vector<uint8_t> out;
    const monitor::Settings &s = v.monitor;
    put(out, uint32_t{0x4E530000} + format);
    put(out, static_cast<uint8_t>(s.enabled));
    put(out, s.k);
    put(out, s.floor);
    put(out, s.learn_s);
    put(out, s.pre_s);
    put(out, s.post_s);
    put(out, s.max_s);
    put(out, s.rhythm_threshold);
    put(out, static_cast<uint8_t>(s.drop));
    put(out, static_cast<uint8_t>(s.fixed));
    put(out, s.horizon_s);
    put(out, s.quantile);
    put(out, v.spectrum_interval_s);
    put(out, static_cast<int32_t>(v.spi_clock_hz));
    put(out, static_cast<uint8_t>(v.spi_dma));
    put(out, static_cast<uint8_t>(v.resampler_dsp));
    put(out, v.range_g);
    const std::string_view mode = v.mode;
    put(out, static_cast<uint8_t>(mode == "monitor" ? 1 : mode == "gsvmulti" ? 2 : 0));
    if (format >= 2) {
        put(out, static_cast<uint8_t>(std::string_view(v.output) == "tcp"));
    }
    std::array<char, 16> name{};
    std::strncpy(name.data(), preset, 15);
    put(out, name);
    return out;
}

setup::Values carbody()
{
    const presets::Preset &preset = *presets::find("rail-carbody", 12);
    setup::Values values = setup::default_values();
    values.range_g = preset.range_g;
    values.monitor = preset.monitor;
    values.spectrum_interval_s = preset.spectrum_interval_s;
    values.spi_clock_hz = 2'000'000;
    values.spi_dma = false;
    values.resampler_dsp = false;
    values.mode = "monitor";
    values.output = "tcp";
    return values;
}

bool same(const setup::Values &a, const setup::Values &b)
{
    for (const setup::Field &field : setup::all_fields()) {
        if (!(field.get(a) == field.get(b))) {
            std::cerr << field.key << " differs\n";
            return false;
        }
    }
    return true;
}

void settings_records_keep_every_value()
{
    const setup::Values values = carbody();
    stored_settings::Settings settings{values, {"rail-carbody"}};
    std::array<uint8_t, stored_settings::settings_bytes> out{};
    assert(stored_settings::encode(settings, out) == out.size());
    stored_settings::Settings back{};
    uint32_t found = 0;
    assert(stored_settings::decode(out, back, found) && found == stored_settings::format);
    assert(same(back.values, values));
    assert(std::string(back.preset.data()) == "rail-carbody");

    // Format 4 keeps the format 3 fields and appends the opt-in flag, format 5 rule B.
    std::vector<uint8_t> v5 = legacy(5, values, "rail-carbody");
    v5.push_back(0);
    put(v5, values.monitor.impact_z);
    assert(bytes(out) == v5);

    // A format 4 record restores rule B as off: the node keeps stage A, as before the update.
    setup::Values rule_b = values;
    rule_b.monitor.impact_z = 3.0f;
    stored_settings::Settings with_rule{rule_b, {"rail-carbody"}};
    assert(stored_settings::encode(with_rule, out) == out.size());
    assert(stored_settings::decode(out, back, found) && back.values.monitor.impact_z == 3.0f);
    std::vector<uint8_t> v4 = legacy(4, rule_b, "rail-carbody");
    v4.push_back(0);
    assert(stored_settings::decode(v4, back, found) && found == 4);
    assert(back.values.monitor.impact_z == 0.0f && same(back.values, values));
    assert(stored_settings::encode(settings, out) == out.size());

    // Too short, too long, unknown tag.
    assert(!stored_settings::decode({out.data(), out.size() - 1}, back, found));
    std::vector<uint8_t> longer = bytes(out);
    longer.push_back(0);
    assert(!stored_settings::decode(longer, back, found));
    std::vector<uint8_t> newer = bytes(out);
    newer[0] = 6;
    assert(!stored_settings::decode(newer, back, found) && found == 6);
    newer[2] = 0;
    assert(!stored_settings::decode(newer, back, found) && found == 0);
}

void format_three_slots_start_with_autonomous_boot_off()
{
    const setup::Values values = carbody();
    assert(!values.autonomous_on_boot);
    const auto old = legacy(3, values, "rail-carbody");
    Record format_three;
    format_three.revision = 8;
    format_three.request_id[0] = 'q';
    format_three.request_crc = 42;
    format_three.size = static_cast<uint16_t>(old.size());
    std::ranges::copy(old, format_three.payload.begin());

    Nvs nvs;
    Store store(nvs);
    assert(store.load() == Loaded::empty);
    assert(store.save(format_three) == Saved::written);
    const int writes = nvs.writes;
    auto loaded = stored_settings::boot(store, std::nullopt);
    assert(loaded.source == stored_settings::Source::slots && loaded.slots == Loaded::ok);
    assert(!loaded.settings.values.autonomous_on_boot && same(loaded.settings.values, values));
    assert(loaded.revision == 8 && loaded.record == format_three);
    assert(nvs.writes == writes);

    loaded.settings.values.autonomous_on_boot = true;
    Record format_four;
    stored_settings::record(loaded.settings, 9, "enable", 43, format_four);
    assert(store.save(format_four) == Saved::written);
    loaded = stored_settings::boot(store, std::nullopt);
    assert(loaded.slots == Loaded::ok && loaded.revision == 9);
    assert(loaded.settings.values.autonomous_on_boot);

    const Key active = store.active() == 0 ? Key::slot_a : Key::slot_b;
    const Key inactive = active == Key::slot_a ? Key::slot_b : Key::slot_a;
    flip(nvs, active, 0);
    loaded = stored_settings::boot(store, std::nullopt);
    assert(loaded.slots == Loaded::fallback && loaded.revision == 8);
    assert(!loaded.settings.values.autonomous_on_boot && loaded.record == format_three);

    flip(nvs, inactive, 0);
    loaded = stored_settings::boot(store, std::nullopt);
    assert(loaded.source == stored_settings::Source::unreadable);
    assert(!loaded.settings.values.autonomous_on_boot && !stored_settings::may_save(loaded));
}

void older_settings_are_migrated_once()
{
    const setup::Values values = carbody();
    for (uint32_t format : {1u, 2u}) {
        Nvs nvs;
        const std::vector<uint8_t> old = legacy(format, values, "rail-carbody");
        Store store(nvs);
        stored_settings::Boot boot = stored_settings::boot(store, old);
        assert(boot.source == stored_settings::Source::migrated);
        assert(boot.migration == Saved::written && boot.revision == 1);
        setup::Values expected = values;
        expected.output = format == 1 ? "usb" : "tcp";  // format 1 had no output: USB
        assert(same(boot.settings.values, expected));
        assert(std::string(boot.settings.preset.data()) == "rail-carbody");
        assert(nvs.writes == 3);  // the slot, its selection and the mark of the old record
        assert(boot.legacy_marked && !boot.legacy_changed);

        // The next boot reads the slots and writes nothing, also with the old key still there.
        Store next(nvs);
        boot = stored_settings::boot(next, old);
        assert(boot.source == stored_settings::Source::slots && boot.revision == 1);
        assert(same(boot.settings.values, expected));
        assert(nvs.writes == 3);
        assert(boot.record == next.record());
    }

    // A cut at any step of the migration: the next boot migrates again or reads the slots,
    // with the same values.
    const std::vector<uint8_t> old = legacy(2, values, "machine");
    for (int at = 0; at < SAVE_STEPS; ++at) {
        for (Fault fault : {Fault::cut_before, Fault::cut_after, Fault::cut_torn}) {
            Nvs nvs;
            nvs.arm(at, fault);
            Store store(nvs);
            nvs.step = -3;  // load() reads three keys first
            stored_settings::boot(store, old);
            nvs.restart();
            Store next(nvs);
            const stored_settings::Boot boot = stored_settings::boot(next, old);
            assert(boot.source == stored_settings::Source::migrated ||
                   boot.source == stored_settings::Source::slots);
            assert(same(boot.settings.values, values) && boot.revision == 1);
        }
    }

    // Unreadable old records are reported, and nothing is written.
    for (std::vector<uint8_t> bad : {std::vector<uint8_t>{1, 2, 3}, legacy(2, values, "")}) {
        if (bad.size() > 3) {
            bad[0] = 9;  // unknown tag
        }
        Nvs nvs;
        Store store(nvs);
        const stored_settings::Boot boot = stored_settings::boot(store, bad);
        assert(boot.source == stored_settings::Source::none && boot.legacy_unreadable);
        assert(nvs.writes == 0 && stored_settings::may_save(boot));
    }
    std::vector<uint8_t> v1_too_long = legacy(1, values, "");
    v1_too_long.push_back(0);  // a format 2 record with the tag of format 1
    Nvs nvs;
    Store store(nvs);
    assert(stored_settings::boot(store, v1_too_long).legacy_unreadable);

    // No old record and no slots: firmware defaults.
    Store empty(nvs);
    const stored_settings::Boot none = stored_settings::boot(empty, std::nullopt);
    assert(none.source == stored_settings::Source::none && !none.legacy_unreadable);
    assert(nvs.writes == 0 && none.revision == 0);
}

void unknown_saved_settings_block_saving()
{
    // A complete slot whose settings record has a newer format.
    std::array<uint8_t, stored_settings::settings_bytes> out{};
    stored_settings::encode({carbody(), {}}, out);
    out[0] = static_cast<uint8_t>(stored_settings::format + 1);
    Record newer;
    newer.revision = 9;
    newer.size = static_cast<uint16_t>(out.size());
    std::memcpy(newer.payload.data(), out.data(), out.size());
    Nvs nvs;
    Store store(nvs);
    store.load();
    assert(store.save(newer) == Saved::written);
    const auto kept = nvs.data;
    Store next(nvs);
    stored_settings::Boot boot = stored_settings::boot(next, std::nullopt);
    assert(boot.source == stored_settings::Source::newer && !stored_settings::may_save(boot));

    // Damaged slots are not migrated over, even with an old record present.
    assert(nvs.data == kept);
    Nvs damaged = nvs;
    flip(damaged, Key::slot_a, 20);
    const auto damaged_kept = damaged.data;
    Store third(damaged);
    boot = stored_settings::boot(third, legacy(2, carbody(), ""));
    assert(boot.source == stored_settings::Source::unreadable && !stored_settings::may_save(boot));
    assert(damaged.data == damaged_kept);
}

// Older firmware changed node/settings after the migration. The slots stay in use, and the
// node says so until the next saved change.
void a_changed_old_record_is_reported()
{
    setup::Values values = carbody();
    const std::vector<uint8_t> before = legacy(2, values, "rail-carbody");
    values.monitor.k += 1.0f;  // for example `trigger k 5` under the old firmware
    const std::vector<uint8_t> after = legacy(2, values, "rail-carbody");
    assert(after != before);
    const auto boot_with = [](Nvs &nvs, const std::vector<uint8_t> &old) {
        Store store(nvs);
        return stored_settings::boot(store, old);
    };

    Nvs nvs;
    assert(boot_with(nvs, before).source == stored_settings::Source::migrated);
    const int writes = nvs.writes;
    stored_settings::Boot boot = boot_with(nvs, before);
    assert(boot.source == stored_settings::Source::slots && !boot.legacy_changed);
    assert(boot.legacy_marked);

    // The old firmware wrote node/settings: reported, not taken over, nothing written.
    for (int restart = 0; restart < 2; ++restart) {
        boot = boot_with(nvs, after);
        assert(boot.source == stored_settings::Source::slots);
        assert(boot.legacy_changed && !boot.legacy_marked);
        assert(boot.settings.values.monitor.k == carbody().monitor.k);
        assert(nvs.writes == writes);
    }
    // Without the old record there is nothing to report.
    assert(!boot_with(nvs, {}).legacy_changed);
    Store plain(nvs);
    assert(!stored_settings::boot(plain, std::nullopt).legacy_changed);

    // The next saved change marks node/settings as it is now, as node_store does.
    {
        Store store(nvs);
        boot = stored_settings::boot(store, after);
        Record changed;
        stored_settings::record({carbody(), {}}, 2, {}, 0, changed);
        assert(store.save(changed) == Saved::written);
        assert(store.set_legacy_mark(*boot.legacy_crc));
    }
    boot = boot_with(nvs, after);
    assert(!boot.legacy_changed && boot.legacy_marked && boot.revision == 2);
    assert(boot_with(nvs, before).legacy_changed);

    // Slots without a mark, as firmware before it saved them: the values are compared.
    Nvs unmarked;
    boot_with(unmarked, before);
    unmarked.data.erase(Key::legacy_mark);
    boot = boot_with(unmarked, before);
    assert(!boot.legacy_changed && !boot.legacy_marked);
    assert(boot_with(unmarked, after).legacy_changed);
    // A damaged mark counts as none.
    Nvs damaged;
    boot_with(damaged, before);
    for (size_t at = 0; at < settings_slots::legacy_mark_bytes; ++at) {
        Nvs copy = damaged;
        flip(copy, Key::legacy_mark, at);
        assert(!boot_with(copy, before).legacy_changed);
        assert(boot_with(copy, after).legacy_changed);
    }

    // Power lost between the slots and the mark of the migration: the next boot finds the
    // migrated values and no mark, and reports nothing.
    for (Fault fault : {Fault::cut_before, Fault::cut_after, Fault::cut_torn}) {
        Nvs cut;
        cut.arm(SAVE_STEPS, fault);
        Store store(cut);
        cut.step = -3;  // load() reads three keys first
        stored_settings::boot(store, before);
        cut.restart();
        boot = boot_with(cut, before);
        assert(boot.source == stored_settings::Source::slots && !boot.legacy_changed);
        assert(boot_with(cut, after).legacy_changed);
    }
}

// ---- Band -------------------------------------------------------------------------------

void a_band_applies_only_where_it_was_learned()
{
    monitor::Status status{};
    status.settings = monitor::default_settings();
    status.settings.impact_z = 0.0f;  // layout 1 holds no impact cluster statistics
    status.band_basis = 3600;
    status.set_size = 3600;
    for (size_t c = 0; c < monitor::channels; ++c) {
        status.channel[c] = {};
        status.channel[c].center = float(c);
        status.channel[c].spread = 0.5f;
        status.channel[c].lo = float(c) - 1;
        status.channel[c].hi = float(c) + 1;
    }
    std::array<uint8_t, stored_settings::band_bytes> out{};
    assert(stored_settings::encode_band(status, 2, out) == out.size());
    monitor::SavedBand band{};
    const monitor::Settings settings = status.settings;
    using stored_settings::BandFit;
    assert(stored_settings::check_band(out, 2, settings, band) == BandFit::ok);
    assert(band.basis == 3600 && band.size == 3600 && band.band[8][3] == 9.0f);
    assert(stored_settings::check_band(out, 4, settings, band) == BandFit::other_range);

    for (int i = 0; i < 5; ++i) {
        monitor::Settings other = settings;
        if (i == 0) {
            other.learn_s = 60;
        } else if (i == 1) {
            other.fixed = !other.fixed;
        } else if (i == 2) {
            other.horizon_s = 7200;
        } else if (i == 3) {
            other.quantile = 0.995f;
        } else {
            other.impact_z = 4.0f;  // learned with rule B off: no cluster statistics
        }
        assert(stored_settings::check_band(out, 2, other, band) == BandFit::other_settings);
    }
    // Layout 2 keeps the rule B setting, the cluster statistics and the longest runs.
    status.settings.impact_z = 4.0f;
    status.channel[5].cluster = {40, 1.0f, 1.5f, 2.0f, 0.25f};
    status.channel[5].run = {3, 7};
    assert(stored_settings::encode_band(status, 2, out) == out.size());
    assert(stored_settings::check_band(out, 2, status.settings, band) == BandFit::ok);
    assert(band.impact_z == 4.0f && band.cluster[5].members == 40 && band.cluster[5].b == 1.5f &&
           band.cluster[5].body_hi == 0.25f && band.longest[5] == 7 && band.longest[4] == 0);
    assert(stored_settings::check_band(out, 2, settings, band) == BandFit::other_settings);
    // Layout 1 of older firmware is still read, and applies with rule B off only.
    std::vector<uint8_t> layout1(out.begin(), out.begin() + stored_settings::band_bytes_layout1);
    layout1[0] = 1;
    assert(stored_settings::check_band(layout1, 2, settings, band) == BandFit::ok);
    assert(band.impact_z == 0.0f && band.cluster[5].members == 0);
    assert(stored_settings::check_band(layout1, 2, status.settings, band) ==
           BandFit::other_settings);
    status.settings.impact_z = 0.0f;
    status.channel[5].cluster = {};
    status.channel[5].run = {};
    assert(stored_settings::encode_band(status, 2, out) == out.size());

    // Settings that do not shape the band do not block it.
    monitor::Settings other = settings;
    other.k = 5.0f;
    other.pre_s = 7;
    assert(stored_settings::check_band(out, 2, other, band) == BandFit::ok);

    std::vector<uint8_t> bad = bytes(out);
    bad.pop_back();
    assert(stored_settings::check_band(bad, 2, settings, band) == BandFit::unreadable);
    bad = bytes(out);
    bad[0] = 3;  // an unknown band layout
    assert(stored_settings::check_band(bad, 2, settings, band) == BandFit::unreadable);
    status.channel[4].hi = std::numeric_limits<float>::quiet_NaN();
    stored_settings::encode_band(status, 2, out);
    assert(stored_settings::check_band(out, 2, settings, band) == BandFit::unreadable);
}

}  // namespace

int main()
{
    saving_and_loading();
    a_restart_after_every_step_keeps_old_or_new();
    the_result_tells_what_a_restart_finds();
    damaged_records_are_found_and_kept();
    settings_records_keep_every_value();
    format_three_slots_start_with_autonomous_boot_off();
    older_settings_are_migrated_once();
    unknown_saved_settings_block_saving();
    a_changed_old_record_is_reported();
    a_band_applies_only_where_it_was_learned();
    return 0;
}
