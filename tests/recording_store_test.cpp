// Host test of the recording ring (main/recording_store.cpp) on a simulated flash device: power
// loss after every sector written, full ring, damaged and unreadable sectors, restart.
#include "recording_store.hpp"

#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <map>
#include <random>
#include <set>
#include <vector>

namespace rs = recording_store;

#define CHECK(condition)                                                        \
    do {                                                                        \
        if (!(condition)) {                                                     \
            std::printf("%s:%d: failed: %s\n", __FILE__, __LINE__, #condition); \
            std::exit(1);                                                       \
        }                                                                       \
    } while (false)

using Bytes = std::vector<uint8_t>;

struct PowerLoss {};

// Keeps only written sectors, so a device can have the size of the real one. Sectors written
// since the last sync() are at risk: at a power loss each one keeps its old content, has the new
// one, holds garbage or cannot be read any more, independently of the others.
class Device : public rs::Device {
public:
    explicit Device(uint64_t sectors) : sectors_(sectors) {}

    uint64_t sectors() const override
    {
        return sectors_;
    }
    bool read(uint64_t sector, std::span<uint8_t> out) override
    {
        CHECK(out.size() % rs::sector_bytes == 0 &&
              sector + out.size() / rs::sector_bytes <= sectors_);
        const bool failing = reads >= burst_at && reads < burst_at + burst;
        ++reads;
        for (size_t i = 0; i < out.size() / rs::sector_bytes; ++i) {
            if (dead || failing || unreadable.contains(sector + i)) {
                return false;
            }
            const auto part = out.subspan(i * rs::sector_bytes, rs::sector_bytes);
            const auto at = content.find(sector + i);
            if (at == content.end()) {
                std::ranges::fill(part, uint8_t{0xFF});
            } else {
                std::ranges::copy(at->second, part.begin());
            }
        }
        return true;
    }
    bool write(uint64_t sector, std::span<const uint8_t> data) override
    {
        CHECK(data.size() % rs::sector_bytes == 0 &&
              sector + data.size() / rs::sector_bytes <= sectors_);
        for (size_t i = 0; i < data.size() / rs::sector_bytes; ++i) {
            if (dead || unwritable.contains(sector + i)) {
                return false;
            }
            step();
            const auto old = content.find(sector + i);
            at_risk.try_emplace(sector + i,
                                old == content.end() ? Bytes(rs::sector_bytes, 0xFF) : old->second);
            const auto part = data.subspan(i * rs::sector_bytes, rs::sector_bytes);
            content[sector + i] = Bytes(part.begin(), part.end());
            unreadable.erase(sector + i);  // the memory replaces a bad sector when it is written
        }
        return true;
    }
    bool sync() override
    {
        if (dead || (sync_fails > 0 && --sync_fails == 0)) {
            return false;
        }
        step();
        at_risk.clear();
        return true;
    }
    // The state after the restart.
    void lose_power(std::mt19937 &random)
    {
        for (auto &[sector, old] : at_risk) {
            switch (random() % 4) {
                case 0:
                    content[sector] = old;
                    break;
                case 1:
                    break;
                case 2:
                    unreadable.insert(sector);
                    break;
                default:
                    for (uint8_t &byte : content[sector]) {
                        byte = static_cast<uint8_t>(random());
                    }
            }
        }
        at_risk.clear();
        steps_left = -1;
    }

    std::map<uint64_t, Bytes> content;
    std::map<uint64_t, Bytes> at_risk;
    std::set<uint64_t> unreadable;
    std::set<uint64_t> unwritable;
    bool dead = false;
    int sync_fails = 0;    // n: the n-th sync() from now on fails
    long steps_left = -1;  // -1: no power loss
    long steps = 0;
    long reads = 0;
    long burst_at = 0;  // read calls that fail for a while, although the sectors are good
    long burst = 0;

private:
    void step()
    {
        ++steps;
        if (steps_left == 0) {
            throw PowerLoss{};
        }
        if (steps_left > 0) {
            --steps_left;
        }
    }
    uint64_t sectors_;
};

constexpr uint32_t CHUNK_SECTORS = 3;
constexpr uint32_t CHUNKS = 21;
constexpr uint32_t START = 5;
constexpr uint64_t SMALL = START + CHUNKS * CHUNK_SECTORS + 1;
constexpr size_t PAYLOAD = (CHUNK_SECTORS - 1) * rs::sector_bytes;

rs::Meta meta_of(uint32_t tag)
{
    rs::Meta meta{};
    for (size_t i = 0; i < meta.size(); ++i) {
        meta[i] = static_cast<uint8_t>(tag * 31 + i);
    }
    return meta;
}

Bytes data_of(uint32_t tag, size_t size)
{
    std::mt19937 random(tag);
    Bytes data(size);
    for (uint8_t &byte : data) {
        byte = static_cast<uint8_t>(random());
    }
    return data;
}

struct Recording {
    uint32_t tag;
    uint64_t first;
    Bytes data;
    bool complete = true;
    uint32_t chunks() const
    {
        return static_cast<uint32_t>((data.size() + PAYLOAD - 1) / PAYLOAD);
    }
};

struct Node {
    explicit Node(Device &device) : store(device, buffer) {}
    Bytes buffer = Bytes(CHUNK_SECTORS * rs::sector_bytes);
    rs::Store store;
};

rs::Result write(rs::Store &store, uint32_t tag, const Bytes &data, size_t piece = 700)
{
    if (const rs::Result result = store.begin(meta_of(tag)); result != rs::Result::ok) {
        return result;
    }
    for (size_t at = 0; at < data.size(); at += piece) {
        const auto part = std::span(data).subspan(at, std::min(piece, data.size() - at));
        if (const rs::Result result = store.append(part); result != rs::Result::ok) {
            return result;
        }
    }
    return store.finish();
}

// Reads a recording. Empty when any chunk is damaged.
Bytes read_all(rs::Store &store, const rs::Info &info)
{
    Bytes all;
    Bytes chunk(store.chunk_bytes());
    for (uint32_t i = 0; i < info.chunks; ++i) {
        std::span<const uint8_t> data;
        if (store.read(info, i, chunk, data) != rs::Read::ok) {
            return {};
        }
        all.insert(all.end(), data.begin(), data.end());
    }
    return all;
}

std::vector<rs::Info> list(rs::Store &store)
{
    std::vector<rs::Info> infos;
    for (auto info = store.newest(); info; info = store.older(*info)) {
        CHECK(infos.empty() || info->first < infos.back().first);
        infos.push_back(*info);
    }
    return infos;
}

// The list must hold exactly the recordings of the model whose first chunk the ring still keeps.
void check_exact(rs::Store &store, const std::vector<Recording> &model, uint64_t next)
{
    CHECK(store.next() == next);
    const uint64_t oldest = next + 1 > CHUNKS ? next + 1 - CHUNKS : 0;
    const std::vector<rs::Info> infos = list(store);
    size_t at = 0;
    for (auto recording = model.rbegin(); recording != model.rend() && recording->first >= oldest;
         ++recording) {
        CHECK(at < infos.size());
        const rs::Info &info = infos[at++];
        CHECK(info.first == recording->first && info.chunks == recording->chunks());
        CHECK(info.bytes == recording->data.size() && info.complete == recording->complete &&
              !info.truncated);
        CHECK(info.meta == meta_of(recording->tag));
        CHECK(read_all(store, info) == recording->data);
    }
    CHECK(at == infos.size());
}

void test_format_and_open()
{
    Device device(SMALL);
    Node node(device);
    CHECK(node.store.begin({}) == rs::Result::not_open);
    CHECK(node.store.open() == rs::Opened::unformatted);
    CHECK(device.content.empty());  // open() never formats
    CHECK(node.store.format(0, CHUNK_SECTORS, START) == rs::Result::invalid);
    CHECK(node.store.format(7, 1, START) == rs::Result::invalid);
    CHECK(node.store.format(7, CHUNK_SECTORS + 1, START) == rs::Result::invalid);  // buffer
    CHECK(node.store.format(7, CHUNK_SECTORS, 0) == rs::Result::invalid);
    CHECK(node.store.format(7, CHUNK_SECTORS, SMALL) == rs::Result::invalid);
    CHECK(device.content.empty());
    CHECK(node.store.format(7, CHUNK_SECTORS, START) == rs::Result::ok);
    CHECK(node.store.chunks() == CHUNKS && node.store.next() == 0 && !node.store.newest());
    CHECK(write(node.store, 1, data_of(1, 4000)) == rs::Result::ok);
    CHECK(node.store.format(7, CHUNK_SECTORS, START) == rs::Result::invalid);  // the same id
    CHECK(node.store.newest());

    // Either superblock copy alone is enough and brings the other one back.
    for (const uint64_t place : {uint64_t{0}, SMALL - 1}) {
        const Bytes good = device.content[place];
        device.content[place].assign(rs::sector_bytes, 0x5A);
        Node again(device);
        CHECK(again.store.open() == rs::Opened::ok && again.store.newest());
        CHECK(device.content[place] == good);
    }
    for (const uint64_t place : {uint64_t{0}, SMALL - 1}) {
        device.unreadable = {place};
        CHECK(Node(device).store.open() == rs::Opened::ok && device.unreadable.empty());
    }
    // The copy of an earlier store that cannot be replaced: refused, before it can come back.
    {
        Device stale = device;
        Node other(stale);
        stale.unwritable = {SMALL - 1};
        CHECK(other.store.format(8, CHUNK_SECTORS, START) == rs::Result::write_failed);
        CHECK(other.store.open() == rs::Opened::damaged &&
              other.store.begin({}) == rs::Result::not_open);
        stale.unwritable.clear();
        CHECK(other.store.open() == rs::Opened::ok && other.store.next() == 0);
        CHECK(stale.content[SMALL - 1] == stale.content[0]);
    }
    // Both damaged, a newer layout, another size, no answer: nothing is written.
    const std::map<uint64_t, Bytes> before = device.content;
    device.content[0][9] ^= 1;
    device.content[SMALL - 1][9] ^= 1;
    device.steps = 0;
    CHECK(Node(device).store.open() == rs::Opened::damaged);
    device.content = before;
    Bytes newer = device.content[0];
    newer[4] = 2;
    const uint32_t crc = rs::crc32(std::span(newer).first(20));
    for (int i = 0; i < 4; ++i) {
        newer[20 + i] = static_cast<uint8_t>(crc >> (8 * i));
    }
    device.content[0] = newer;
    CHECK(Node(device).store.open() == rs::Opened::newer);
    device.content = before;
    device.unreadable = {0, SMALL - 1};
    CHECK(Node(device).store.open() == rs::Opened::read_failed);
    device.unreadable.clear();
    device.dead = true;
    CHECK(Node(device).store.open() == rs::Opened::read_failed);
    device.dead = false;
    Device smaller(START + 4);
    smaller.content[0] = before.at(0);
    CHECK(Node(smaller).store.open() == rs::Opened::wrong_size);
    rs::Store tight(device, std::span<uint8_t>(node.buffer).first(1024));
    CHECK(tight.open() == rs::Opened::buffer_too_small);
    CHECK(device.steps == 0);

    // A new store does not show recordings of the one before.
    const rs::Info earlier = *node.store.newest();
    CHECK(node.store.format(8, CHUNK_SECTORS, START) == rs::Result::ok);
    CHECK(node.store.next() == 0 && !node.store.newest());
    device.reads = 0;
    CHECK(!node.store.older(earlier) && device.reads == 0);
    // An Info from before does not read what has the same number now.
    CHECK(write(node.store, 2, data_of(2, 4000)) == rs::Result::ok &&
          node.store.newest()->first == earlier.first);
    Bytes payload(node.store.payload_bytes());
    std::span<const uint8_t> data;
    CHECK(node.store.read(earlier, 0, payload, data) == rs::Read::damaged && data.empty());
}

// Many laps with random lengths. After every recording the list matches the model, also after a
// restart.
void test_ring()
{
    std::mt19937 random(1);
    Device device(SMALL);
    Node node(device);
    CHECK(node.store.format(7, CHUNK_SECTORS, START) == rs::Result::ok);
    std::vector<Recording> model;
    uint64_t next = 0;
    for (uint32_t tag = 1; tag <= 400; ++tag) {
        // Whole chunks are the edge case of finish().
        const size_t size =
            tag % 5 == 0 ? PAYLOAD * (1 + random() % 4) : 1 + random() % (PAYLOAD * 6);
        const Recording recording{tag, next, data_of(tag, size)};
        CHECK(write(node.store, tag, recording.data, 1 + random() % 3000) == rs::Result::ok);
        next += recording.chunks();
        model.push_back(recording);
        check_exact(node.store, model, next);
        Node restarted(device);
        CHECK(restarted.store.open() == rs::Opened::ok && !restarted.store.full_scan());
        check_exact(restarted.store, model, next);
    }
}

void test_api()
{
    Device device(SMALL);
    Node node(device);
    CHECK(node.store.format(7, CHUNK_SECTORS, START) == rs::Result::ok);
    CHECK(node.store.append(data_of(1, 5)) == rs::Result::not_open &&
          node.store.finish() == rs::Result::not_open);
    CHECK(node.store.begin({}) == rs::Result::ok && node.store.begin({}) == rs::Result::busy);
    CHECK(node.store.format(9, CHUNK_SECTORS, START) == rs::Result::busy);
    CHECK(node.store.finish() == rs::Result::empty && !node.store.newest() &&
          node.store.next() == 0);

    // The longest recording takes every position but one. More is cut off, and it says so.
    const Bytes longest = data_of(2, PAYLOAD * (CHUNKS - 1));
    CHECK(write(node.store, 2, longest) == rs::Result::ok);
    CHECK(!node.store.newest()->truncated && read_all(node.store, *node.store.newest()) == longest);
    CHECK(node.store.begin(meta_of(3)) == rs::Result::ok);
    CHECK(node.store.append(data_of(2, longest.size() + 1)) == rs::Result::too_long);
    CHECK(node.store.append(data_of(2, 1)) == rs::Result::too_long);
    CHECK(node.store.finish() == rs::Result::ok);
    CHECK(node.store.newest()->truncated && read_all(node.store, *node.store.newest()) == longest);

    // An open recording is not listed; reading what it overwrites says so.
    const rs::Info before = *node.store.newest();
    CHECK(node.store.begin(meta_of(4)) == rs::Result::ok);
    CHECK(node.store.newest()->first == before.first);
    CHECK(node.store.append(data_of(4, PAYLOAD * 3)) == rs::Result::ok);
    CHECK(!node.store.newest());
    Bytes chunk(node.store.chunk_bytes());
    std::span<const uint8_t> data;
    CHECK(node.store.read(before, 0, chunk, data) == rs::Read::gone && data.empty());
    node.store.abandon();
    CHECK(!node.store.newest()->complete && node.store.newest()->chunks == 2);
}

// The readable chunks from the start of a recording.
Bytes read_start(rs::Store &store, const rs::Info &info)
{
    Bytes all;
    Bytes chunk(store.chunk_bytes());
    std::span<const uint8_t> data;
    for (uint32_t i = 0; i < info.chunks && store.read(info, i, chunk, data) == rs::Read::ok; ++i) {
        all.insert(all.end(), data.begin(), data.end());
    }
    return all;
}

// Checks a store after a restart: every finished recording the ring still keeps is listed and
// unchanged. Of the others, listed or not, only a correct beginning can be read. `true_next` is
// the number behind the last chunk that was written completely.
void check_restarted(rs::Store &store, const std::vector<Recording> &finished,
                     const std::vector<Recording> &others, uint64_t true_next)
{
    CHECK(store.next() >= true_next);
    const uint64_t oldest = store.next() + 1 > CHUNKS ? store.next() + 1 - CHUNKS : 0;
    const std::vector<rs::Info> infos = list(store);
    for (const Recording &recording : finished) {
        const auto found = std::ranges::find(infos, recording.first, &rs::Info::first);
        if (recording.first >= oldest) {
            CHECK(found != infos.end() && found->complete && found->meta == meta_of(recording.tag));
            CHECK(read_all(store, *found) == recording.data);
        } else {
            CHECK(found == infos.end());
        }
    }
    for (const rs::Info &info : infos) {
        if (std::ranges::find(finished, info.first, &Recording::first) != finished.end()) {
            continue;
        }
        const Bytes data = read_start(store, info);
        const auto fits = [&](const Recording &r) {
            return r.first == info.first && meta_of(r.tag) == info.meta &&
                   data.size() <= r.data.size() &&
                   std::equal(data.begin(), data.end(), r.data.begin());
        };
        CHECK(std::ranges::any_of(others, fits));
    }
}

// Cuts the power at every step of a recording, at every place of the ring, with several outcomes
// for the sectors at risk. A second power loss hits the first recording after the restart.
long test_power_loss()
{
    std::mt19937 random(2);
    long cuts = 0;
    for (uint32_t filled = 0; filled < CHUNKS * 2 + 2; ++filled) {
        Device start(SMALL);
        std::vector<Recording> model;
        uint64_t next = 0;
        {
            Node node(start);
            CHECK(node.store.format(7, CHUNK_SECTORS, START) == rs::Result::ok);
            for (uint32_t tag = 100; next < filled; ++tag) {
                const size_t chunks = std::min<size_t>(1 + tag % 3, filled - next);
                const Recording recording{tag, next, data_of(tag, chunks * PAYLOAD - tag % 600)};
                CHECK(write(node.store, tag, recording.data) == rs::Result::ok);
                model.push_back(recording);
                next += chunks;
            }
        }
        const Recording interrupted{1, next, data_of(1, PAYLOAD * 3 - 100)};
        for (long cut = 0;; ++cut) {
            bool finished = false;
            for (int outcome = 0; outcome < 12 && !finished; ++outcome) {
                Device device = start;
                Node node(device);
                CHECK(node.store.open() == rs::Opened::ok);
                device.steps_left = cut;
                try {
                    CHECK(write(node.store, 1, interrupted.data) == rs::Result::ok);
                    finished = true;
                    break;
                } catch (const PowerLoss &) {
                    device.lose_power(random);
                    ++cuts;
                }
                Node second(device);
                CHECK(second.store.open() == rs::Opened::ok);
                // Without unreadable sectors at most the chunk being written is lost.
                const uint64_t written =
                    next + static_cast<uint64_t>(cut) / (CHUNK_SECTORS + 2);  // two syncs per chunk
                check_restarted(second.store, model, {interrupted}, written);
                CHECK(second.store.next() <= written + 2);

                const Recording again{2, second.store.next(), data_of(2, PAYLOAD * 2 + 5)};
                std::vector<Recording> done = model;
                device.steps_left = static_cast<long>(random() % 14);
                try {
                    CHECK(write(second.store, 2, again.data) == rs::Result::ok);
                    device.steps_left = -1;
                    done.push_back(again);
                } catch (const PowerLoss &) {
                    device.lose_power(random);
                    ++cuts;
                }
                Node third(device);
                CHECK(third.store.open() == rs::Opened::ok);
                check_restarted(third.store, done, {interrupted, again}, again.first);
                const Recording last{3, third.store.next(), data_of(3, PAYLOAD * 2 + 7)};
                CHECK(write(third.store, 3, last.data) == rs::Result::ok);
                done.push_back(last);
                Node fourth(device);
                CHECK(fourth.store.open() == rs::Opened::ok);
                check_restarted(fourth.store, done, {interrupted, again}, last.first + 3);
            }
            if (finished) {
                break;
            }
        }
    }
    return cuts;
}

// Formatting again: afterwards the old store is complete or the new one is empty.
void test_power_loss_format()
{
    std::mt19937 random(3);
    Device start(SMALL);
    Node node(start);
    CHECK(node.store.format(7, CHUNK_SECTORS, START) == rs::Result::ok);
    const std::vector<Recording> model{{1, 0, data_of(1, 3000)}};
    CHECK(write(node.store, 1, model[0].data) == rs::Result::ok);
    int old_kept = 0;
    int emptied = 0;
    for (long cut = 0; cut < 4; ++cut) {
        for (int outcome = 0; outcome < 30; ++outcome) {
            Device device = start;
            Node formatting(device);
            device.steps_left = cut;
            try {
                (void)formatting.store.format(8, CHUNK_SECTORS, START);
                CHECK(false);
            } catch (const PowerLoss &) {
                device.lose_power(random);
            }
            for (int restart = 0; restart < 2; ++restart) {  // the first one repairs the copies
                Node after(device);
                CHECK(after.store.open() == rs::Opened::ok);
                if (after.store.next() == 0) {
                    CHECK(!after.store.newest());
                    emptied += restart;
                } else {
                    check_exact(after.store, model, 3);
                    old_kept += restart;
                }
                CHECK(device.content[0] == device.content[SMALL - 1]);
            }
        }
    }
    CHECK(old_kept > 0 && emptied > 0);
}

// Damaged and unreadable sectors anywhere: every untouched recording stays readable, nothing
// wrong is ever returned, and writing goes on after the newest readable chunk.
long test_damage()
{
    std::mt19937 random(4);
    long scans = 0;
    for (int round = 0; round < 3000; ++round) {
        Device device(SMALL);
        Node node(device);
        CHECK(node.store.format(7, CHUNK_SECTORS, START) == rs::Result::ok);
        std::vector<Recording> model;
        uint64_t next = 0;
        const uint64_t target = random() % (CHUNKS * 3);
        for (uint32_t tag = 1; next < target; ++tag) {
            const Recording recording{tag, next,
                                      data_of(tag + round * 100, 1 + random() % (PAYLOAD * 4))};
            CHECK(write(node.store, tag, recording.data) == rs::Result::ok);
            model.push_back(recording);
            next += recording.chunks();
        }
        std::set<uint32_t> hurt;  // positions
        const uint32_t from = random() % CHUNKS;
        const uint32_t run = 1 + random() % 12;
        for (uint32_t i = 0; i < run; ++i) {
            const uint32_t position = (from + i) % CHUNKS;
            const uint64_t sector = START + position * CHUNK_SECTORS + random() % CHUNK_SECTORS;
            hurt.insert(position);
            if (random() % 2) {
                device.unreadable.insert(sector);
            } else if (device.content.contains(sector)) {
                device.content[sector][random() % 100] ^= 0x10;
            }
        }
        Node after(device);
        const rs::Opened opened = after.store.open();
        if (opened == rs::Opened::read_failed) {
            CHECK(!device.unreadable.empty());  // nothing readable left, and the device is to blame
            continue;
        }
        CHECK(opened == rs::Opened::ok);
        scans += after.store.full_scan();
        std::map<uint64_t, rs::Info> listed;
        for (const rs::Info &info : list(after.store)) {
            listed[info.first] = info;
        }
        // Unreadable chunks behind the newest one are left out, which moves the end of the list.
        const uint64_t end = std::max(next, after.store.next());
        const uint64_t oldest = end + 1 > CHUNKS ? end + 1 - CHUNKS : 0;
        for (const Recording &recording : model) {
            bool whole = true;
            for (uint64_t s = recording.first; s < recording.first + recording.chunks(); ++s) {
                whole = whole && !hurt.contains(static_cast<uint32_t>(s % CHUNKS));
            }
            const auto found = listed.find(recording.first);
            if (whole && recording.first >= oldest) {
                CHECK(found != listed.end() &&
                      read_all(after.store, found->second) == recording.data);
            } else if (found != listed.end()) {
                const Bytes data = read_all(after.store, found->second);
                CHECK(std::equal(
                    data.begin(), data.end(), recording.data.begin(),
                    recording.data.begin() + std::min(data.size(), recording.data.size())));
                CHECK(!found->second.complete || data.empty() || data == recording.data);
            }
        }
        const Bytes fresh = data_of(9, 2500);
        CHECK(write(after.store, 9, fresh) == rs::Result::ok);
        Node last(device);
        CHECK(last.store.open() == rs::Opened::ok);
        CHECK(last.store.newest()->meta == meta_of(9) &&
              read_all(last.store, *last.store.newest()) == fresh);
    }
    return scans;
}

// After damage the numbers of an older recording can lie right behind a new one that has the
// same first number. The checksum chain keeps the two apart.
void test_chain()
{
    Device device(SMALL);
    Node node(device);
    CHECK(node.store.format(7, CHUNK_SECTORS, START) == rs::Result::ok);
    const Device empty = device;
    CHECK(write(node.store, 1, data_of(1, PAYLOAD * 3)) == rs::Result::ok);
    Device other = empty;
    Node writer(other);
    CHECK(writer.store.open() == rs::Opened::ok);
    CHECK(write(writer.store, 2, data_of(2, PAYLOAD * 3)) == rs::Result::ok);
    for (uint32_t i = 0; i < CHUNK_SECTORS; ++i) {
        device.content[START + i] = other.content[START + i];  // chunk 0 of the other recording
    }
    Node mixed(device);
    CHECK(mixed.store.open() == rs::Opened::ok);
    Bytes chunk(mixed.store.chunk_bytes());
    std::span<const uint8_t> data;
    CHECK(mixed.store.newest()->chunks == 3);
    CHECK(mixed.store.read(*mixed.store.newest(), 1, chunk, data) == rs::Read::damaged &&
          data.empty());
}

// Every finished recording the ring still keeps is listed and unchanged.
void check_finished(rs::Store &store, const std::vector<Recording> &model)
{
    const uint64_t oldest = store.next() + 1 > CHUNKS ? store.next() + 1 - CHUNKS : 0;
    const std::vector<rs::Info> infos = list(store);
    for (const Recording &recording : model) {
        if (recording.complete && recording.first >= oldest) {
            const auto found = std::ranges::find(infos, recording.first, &rs::Info::first);
            CHECK(found != infos.end() && found->complete &&
                  read_all(store, *found) == recording.data);
        }
    }
}

// The bad sector is the header of a chunk (nothing of the chunk arrives) or its payload (the
// header arrives, so the failed chunk is listed and read() reports it as damaged).
void test_write_errors(uint32_t bad_sector)
{
    const auto check = [&](rs::Store &store, const std::vector<Recording> &model, uint64_t next) {
        bad_sector == 0 ? check_exact(store, model, next) : check_finished(store, model);
        CHECK(store.next() == next);
    };
    Device device(SMALL);
    Node node(device);
    CHECK(node.store.format(7, CHUNK_SECTORS, START) == rs::Result::ok);
    std::vector<Recording> model{{1, 0, data_of(1, PAYLOAD * 2)}};
    CHECK(write(node.store, 1, model[0].data) == rs::Result::ok);
    device.unwritable.insert(START + 3 * CHUNK_SECTORS + bad_sector);  // in chunk 3
    CHECK(write(node.store, 2, data_of(2, PAYLOAD * 3)) == rs::Result::write_failed);
    CHECK(node.store.append(data_of(2, 1)) == rs::Result::not_open);
    Recording partial{2, 2, data_of(2, PAYLOAD), false};
    model.push_back(partial);
    const Bytes later = data_of(3, PAYLOAD * 2);
    CHECK(write(node.store, 3, later) == rs::Result::ok);  // leaves chunk 3 out
    model.push_back({3, 4, later});
    // Chunk 2 was written before the failure and stays readable as an incomplete recording.
    model[1].data.resize(PAYLOAD);
    const Bytes begun = data_of(2, PAYLOAD * 3);
    std::copy_n(begun.begin(), PAYLOAD, model[1].data.begin());
    check(node.store, model, 6);
    // Laps over the bad place, with restarts.
    uint64_t next = 6;
    for (uint32_t tag = 4; tag < 120; ++tag) {
        const Bytes data = data_of(tag, PAYLOAD + tag);
        const rs::Result result = write(node.store, tag, data);
        // On the first chunk the recording moves on, on the second one it ends there.
        const bool failed = (next + 1) % CHUNKS == 3;
        CHECK(result == (failed ? rs::Result::write_failed : rs::Result::ok));
        if (next % CHUNKS == 3) {
            ++next;
        }
        model.push_back(
            {tag, next, failed ? Bytes(data.begin(), data.begin() + PAYLOAD) : data, !failed});
        next += 2;
        check(node.store, model, next);
        if (!failed) {  // right after a failure a restart tries the bad place again
            Node restarted(device);
            CHECK(restarted.store.open() == rs::Opened::ok);
            check(restarted.store, model, next);
        }
    }
    // A dead device does not empty the list.
    const size_t listed = list(node.store).size();
    device.dead = true;
    for (int i = 0; i < 50; ++i) {
        CHECK(write(node.store, 200, data_of(200, 10)) == rs::Result::write_failed);
    }
    device.dead = false;
    CHECK(node.store.next() == next && list(node.store).size() == listed);
}

// A sync() that fails, or a memory that refuses every payload but takes headers: neither the list
// nor what is on the device loses an earlier recording, and no failed one is listed twice.
void test_failed_recordings()
{
    for (int kind = 0; kind < 4; ++kind) {
        Device device(SMALL);
        Node node(device);
        CHECK(node.store.format(7, CHUNK_SECTORS, START) == rs::Result::ok);
        std::vector<Recording> model;
        for (uint32_t tag = 0; tag < 30; ++tag) {
            model.push_back({tag, tag, data_of(tag, 700)});
            CHECK(write(node.store, tag, model.back().data) == rs::Result::ok);
        }
        if (kind < 2) {
            device.sync_fails = 1 + kind;  // after the payload, after the header
        } else {
            for (uint64_t sector = START; sector < SMALL - 1; ++sector) {
                if (kind == 3 || (sector - START) % CHUNK_SECTORS != 0) {
                    device.unwritable.insert(sector);
                }
            }
        }
        CHECK(write(node.store, 99, data_of(99, 700)) == rs::Result::write_failed);
        const size_t kept = kind == 1 ? CHUNKS - 2 : CHUNKS - 1;
        const auto listed = [&](rs::Store &store) {
            const std::vector<rs::Info> infos = list(store);
            size_t good = 0;
            for (const rs::Info &info : infos) {
                good += info.first < 30 && read_all(store, info) == model[info.first].data;
            }
            CHECK(good == kept && infos.size() == CHUNKS - 1);
        };
        listed(node.store);
        Node after(device);
        CHECK(after.store.open() == rs::Opened::ok);
        listed(after.store);
    }
}

// Neighbouring bad places with a restart after every recording, as in interval mode.
void test_bad_places()
{
    for (uint32_t bad = 1; bad <= 9; ++bad) {
        Device device(SMALL);
        Node node(device);
        CHECK(node.store.format(7, CHUNK_SECTORS, START) == rs::Result::ok);
        for (uint32_t i = 0; i < bad; ++i) {
            device.unwritable.insert(START + (2 + i) * CHUNK_SECTORS);
        }
        for (uint32_t tag = 1; tag < 100; ++tag) {
            Node restarted(device);
            CHECK(restarted.store.open() == rs::Opened::ok);
            const Bytes data = data_of(tag, 900);
            CHECK(write(restarted.store, tag, data) == rs::Result::ok);
            Node again(device);
            CHECK(again.store.open() == rs::Opened::ok);
            CHECK(again.store.newest()->meta == meta_of(tag) &&
                  read_all(again.store, *again.store.newest()) == data);
        }
    }
}

// Good sectors that fail to read for a while during open(): nothing finished may be overwritten.
long test_passing_read_errors()
{
    std::mt19937 random(8);
    long refused = 0;
    for (int round = 0; round < 12000; ++round) {
        Device device(SMALL);
        Node node(device);
        CHECK(node.store.format(7, CHUNK_SECTORS, START) == rs::Result::ok);
        std::vector<Recording> model;
        uint64_t next = 0;
        const uint64_t target = random() % (CHUNKS * 3);
        for (uint32_t tag = 1; next < target; ++tag) {
            const Recording recording{tag, next, data_of(tag, 1 + random() % (PAYLOAD * 3))};
            CHECK(write(node.store, tag, recording.data) == rs::Result::ok);
            model.push_back(recording);
            next += recording.chunks();
        }
        if (round % 3 == 0) {  // some neighbouring sectors, during the whole open()
            const uint64_t from = START + random() % (CHUNKS * CHUNK_SECTORS);
            for (uint64_t sector = from; sector < std::min(from + 1 + random() % 40, SMALL - 1);
                 ++sector) {
                device.unreadable.insert(sector);
            }
        } else {  // everything, for some read calls
            device.reads = 0;
            device.burst_at = static_cast<long>(random() % 200);
            device.burst = 1 + static_cast<long>(random() % (round % 3 == 1 ? 6 : 600));
        }
        Node after(device);
        const rs::Opened opened = after.store.open();
        device.burst = 0;
        device.unreadable.clear();
        if (opened != rs::Opened::ok) {
            CHECK(opened == rs::Opened::read_failed);
            ++refused;
            CHECK(after.store.open() == rs::Opened::ok);
            CHECK(after.store.next() == next);
        }
        check_restarted(after.store, model, {}, next);
        const Recording fresh{999, after.store.next(), data_of(999, 1500)};
        CHECK(write(after.store, 999, fresh.data) == rs::Result::ok);
        model.push_back(fresh);
        Node last(device);
        CHECK(last.store.open() == rs::Opened::ok);
        check_restarted(last.store, model, {}, fresh.first + 2);
    }
    return refused;
}

// Bad places on write next to damaged chunks: the newest recording is still found.
void test_skipped_and_damaged()
{
    Device device(SMALL);
    Node node(device);
    CHECK(node.store.format(7, CHUNK_SECTORS, START) == rs::Result::ok);
    for (uint32_t tag = 0; tag < 23; ++tag) {
        CHECK(write(node.store, tag, data_of(tag, 100)) == rs::Result::ok);
    }
    for (uint32_t position = 2; position < 6; ++position) {
        device.unwritable.insert(START + position * CHUNK_SECTORS);
    }
    for (uint32_t tag = 30; tag < 33; ++tag) {
        CHECK(write(node.store, tag, data_of(tag, 100)) == rs::Result::ok);
    }
    for (const bool garbage : {false, true}) {
        Device hurt = device;
        for (const uint32_t position : {0, 1, 6, 7}) {
            const uint64_t sector = START + position * CHUNK_SECTORS;
            garbage ? hurt.content[sector].assign(rs::sector_bytes, 1)
                    : void(hurt.unreadable.insert(sector));
        }
        Node after(hurt);
        CHECK(after.store.open() == rs::Opened::ok && after.store.next() == 30);
        CHECK(read_all(after.store, *after.store.newest()) == data_of(32, 100));
    }
}

// The size of the memory on Rev A (4 Gbit): the start must stay short.
void test_full_size()
{
    constexpr uint64_t sectors = uint64_t{512} * 1024 * 1024 / rs::sector_bytes;
    Device device(sectors);
    Bytes buffer(64 * rs::sector_bytes);
    rs::Store store(device, buffer);
    CHECK(store.format(7, 64, 8192) == rs::Result::ok);
    CHECK(store.chunks() == 16255);
    const Bytes clip = data_of(1, 1'703'936);  // the 1.7 MB of one raw window
    long most = 0;
    for (int i = 0; i < 330; ++i) {  // more than one lap
        CHECK(write(store, 1, clip, 65536) == rs::Result::ok);
        if (i % 30 == 0 || i > 300) {
            rs::Store restarted(device, buffer);
            device.reads = 0;
            CHECK(restarted.open() == rs::Opened::ok && !restarted.full_scan());
            most = std::max(most, device.reads);
            CHECK(restarted.next() == store.next());
        }
    }
    {
        // Bad sectors for good near the newest chunk must not cost a full scan.
        Device hurt = device;
        const uint64_t at = store.next() % store.chunks();
        for (const uint64_t behind : {0, 1, 5, 9}) {
            hurt.unreadable.insert(8192 + (at + behind) * 64);
        }
        rs::Store restarted(hurt, buffer);
        hurt.reads = 0;
        CHECK(restarted.open() == rs::Opened::ok && !restarted.full_scan());
        CHECK(restarted.next() == store.next() + 2);
        std::printf("with four bad headers behind the newest chunk: %ld reads\n", hurt.reads);
        CHECK(hurt.reads < 600);
    }
    const std::vector<rs::Info> infos = list(store);
    std::printf(
        "full size: %u chunks, %zu clips of %zu bytes kept, at most %ld reads at the start\n",
        store.chunks(), infos.size(), clip.size(), most);
    CHECK(infos.size() == 306 && most < 260);
    CHECK(read_all(store, infos.front()) == clip && read_all(store, infos.back()) == clip);
}

int main()
{
    const Bytes known{'1', '2', '3', '4', '5', '6', '7', '8', '9'};
    CHECK(rs::crc32(known) == 0xCBF43926);
    test_format_and_open();
    test_ring();
    test_api();
    const long cuts = test_power_loss();
    test_power_loss_format();
    const long scans = test_damage();
    const long refused = test_passing_read_errors();
    test_bad_places();
    test_failed_recordings();
    test_skipped_and_damaged();
    test_chain();
    test_write_errors(0);
    test_write_errors(1);
    test_full_size();
    std::printf(
        "recording_store: ok, %ld power losses, 3000 damaged rings (%ld full scans), "
        "12000 starts with read errors (%ld refused)\n",
        cuts, scans, refused);
}
