#include "recording_store.hpp"

#include <algorithm>
#include <cstring>

namespace recording_store {
namespace {

constexpr uint32_t SUPER_MAGIC = 0x53524E31;  // "1NRS" on the device: node recording store
constexpr uint32_t CHUNK_MAGIC = 0x43524E31;  // "1NRC": node recording chunk
constexpr uint16_t FLAG_LAST = 1;
constexpr uint16_t FLAG_TRUNCATED = 2;
constexpr size_t SUPER_CRC = 20;  // offset of the checksum
constexpr size_t CHUNK_CRC = 36 + meta_bytes;
constexpr uint32_t GROUP = 8;  // open() copes with this many unreadable neighbours less one
constexpr int READ_TRIES = 3;
constexpr int SEARCHES = 5;
constexpr uint32_t MAX_UNREADABLE = 16;  // neighbouring chunks behind the newest one
constexpr uint32_t WRITE_TRIES = 16;     // positions tried for the first chunk of a recording

constexpr std::array<uint32_t, 256> CRC_TABLE = [] {
    std::array<uint32_t, 256> table{};
    for (uint32_t i = 0; i < table.size(); ++i) {
        uint32_t value = i;
        for (int bit = 0; bit < 8; ++bit) {
            value = (value >> 1) ^ (0xEDB88320u & (0u - (value & 1u)));
        }
        table[i] = value;
    }
    return table;
}();

// Little-endian field access, so struct padding and alignment never reach the device.
template <typename T>
void put(std::span<uint8_t> out, size_t at, T value)
{
    for (size_t i = 0; i < sizeof(T); ++i) {
        out[at + i] = static_cast<uint8_t>(value >> (8 * i));
    }
}

template <typename T>
T get(std::span<const uint8_t> in, size_t at)
{
    T value = 0;
    for (size_t i = 0; i < sizeof(T); ++i) {
        value |= static_cast<T>(T{in[at + i]} << (8 * i));
    }
    return value;
}

enum class Super : uint8_t { missing, valid, damaged, newer };

// magic, layout, 0, store id, chunk sectors, first sector, checksum. The checksum keeps its
// place in later layouts, so a newer layout is recognised and never taken for damage.
Super check_super(std::span<const uint8_t> sector)
{
    if (get<uint32_t>(sector, 0) != SUPER_MAGIC) {
        return Super::missing;
    }
    if (get<uint32_t>(sector, SUPER_CRC) != crc32(sector.first(SUPER_CRC))) {
        return Super::damaged;
    }
    const uint16_t found = get<uint16_t>(sector, 4);
    return found > layout ? Super::newer : found == layout ? Super::valid : Super::damaged;
}

size_t whole_sectors(size_t bytes)
{
    return (bytes + sector_bytes - 1) / sector_bytes * sector_bytes;
}

// Chunks between the start of the ring and the superblock copy in the last sector.
uint32_t chunks_on(uint64_t sectors, uint32_t chunk_sectors, uint32_t first_sector)
{
    if (chunk_sectors < 2 || chunk_sectors > max_chunk_sectors || first_sector < 1 ||
        sectors <= uint64_t{first_sector} + 1) {
        return 0;
    }
    const uint64_t count = (sectors - first_sector - 1) / chunk_sectors;
    return count < min_chunks || count > UINT32_MAX / 2 ? 0 : static_cast<uint32_t>(count);
}

}  // namespace

uint32_t crc32(std::span<const uint8_t> data)
{
    uint32_t crc = ~0u;
    for (const uint8_t byte : data) {
        crc = (crc >> 8) ^ CRC_TABLE[(crc ^ byte) & 0xFF];
    }
    return ~crc;
}

bool Store::read_retry(uint64_t sector, std::span<uint8_t> out)
{
    for (int i = 0; i < READ_TRIES; ++i) {
        if (device_.read(sector, out)) {
            return true;
        }
    }
    ++read_errors_;
    return false;
}

std::optional<Store::Header> Store::decode(std::span<const uint8_t> in, uint32_t position) const
{
    if (get<uint32_t>(in, 0) != CHUNK_MAGIC || get<uint16_t>(in, 4) != layout ||
        get<uint32_t>(in, 8) != store_id_ ||
        get<uint32_t>(in, CHUNK_CRC) != crc32(in.first(CHUNK_CRC))) {
        return std::nullopt;
    }
    Header header;
    header.flags = get<uint16_t>(in, 6);
    header.sequence = get<uint64_t>(in, 12);
    header.index = get<uint32_t>(in, 20);
    header.size = get<uint32_t>(in, 24);
    header.previous = get<uint32_t>(in, 28);
    header.payload_crc = get<uint32_t>(in, 32);
    header.crc = get<uint32_t>(in, CHUNK_CRC);
    std::copy_n(in.begin() + 36, meta_bytes, header.meta.begin());
    if (header.sequence % chunks_ != position || header.index > header.sequence ||
        header.index >= chunks_ || header.size == 0 || header.size > payload_bytes()) {
        return std::nullopt;
    }
    return header;
}

std::optional<Store::Header> Store::header_at(uint32_t position)
{
    if (!read_retry(sector_of(position), sector_)) {
        return std::nullopt;
    }
    const std::optional<Header> header = decode(sector_, position);
    if (header && (!newest_seen_ || header->sequence > *newest_seen_)) {
        newest_seen_ = header->sequence;
    }
    return header;
}

// Whether one of the GROUP positions from `position` on holds chunk `sequence` or a later one.
bool Store::reaches(uint32_t position, uint64_t sequence)
{
    for (uint32_t i = position; i < std::min(position + GROUP, chunks_); ++i) {
        const std::optional<Header> header = header_at(i);
        if (header && header->sequence >= sequence) {
            return true;
        }
    }
    return false;
}

// Whether one of the GROUP positions from `offset` on behind chunk `sequence` holds a later chunk.
bool Store::newer_behind(uint64_t sequence, uint32_t offset)
{
    for (uint32_t i = offset; i < std::min(offset + GROUP, chunks_); ++i) {
        const std::optional<Header> header =
            header_at(static_cast<uint32_t>((sequence + i) % chunks_));
        if (header && header->sequence > sequence) {
            return true;
        }
    }
    return false;
}

// Whether the next GROUP positions that can be read hold nothing later than chunk `sequence`.
// Some may be unreadable for good, but too many leave the result open.
bool Store::is_edge(uint64_t sequence, uint32_t offset)
{
    uint32_t readable = 0;
    for (uint32_t i = offset; i < std::min(offset + GROUP + MAX_UNREADABLE, chunks_); ++i) {
        const uint32_t errors = read_errors_;
        const std::optional<Header> header =
            header_at(static_cast<uint32_t>((sequence + i) % chunks_));
        if (header && header->sequence > sequence) {
            return false;
        }
        if (read_errors_ == errors && ++readable == GROUP) {
            return true;
        }
    }
    return false;
}

// Along the positions the ring holds the current lap up to the newest chunk and the lap before
// after it, so a binary search finds the edge. Looking at groups lets it pass damaged chunks.
// The result counts only if nothing behind it is newer. Otherwise every header is read instead.
std::optional<uint64_t> Store::find_newest()
{
    newest_seen_.reset();
    full_scan_ = false;
    reaches(0, UINT64_MAX);  // reads the whole first group
    std::optional<uint64_t> found;
    if (newest_seen_) {
        const uint64_t lap =
            *newest_seen_ - *newest_seen_ % chunks_;  // first chunk of the current lap
        uint32_t low = 0;
        uint32_t high = chunks_;
        while (high - low > 1) {
            const uint32_t middle = low + (high - low) / 2;
            (reaches(middle, lap) ? low : high) = middle;
        }
        found = lap + low;
    }
    // Without a result position 0 stands for the edge.
    const uint64_t edge = found.value_or(0);
    bool doubt = !is_edge(edge, found ? 1 : 0);
    for (uint32_t offset = 1 + GROUP; offset < chunks_ && !doubt;
         offset += std::max(offset - 1, GROUP)) {
        doubt = newer_behind(edge, offset);
    }
    if (!doubt && newest_seen_ == found) {
        return found;
    }
    full_scan_ = true;
    for (uint32_t i = 0; i < chunks_; ++i) {
        header_at(i);
    }
    return newest_seen_;
}

// Reads chunk `sequence` with its payload and checks both. Reads only the sectors in use: what
// lies behind a short last chunk is older data and may be unreadable.
std::optional<Store::Header> Store::load(uint64_t sequence, std::span<uint8_t> payload)
{
    const uint32_t position = static_cast<uint32_t>(sequence % chunks_);
    const std::optional<Header> header = header_at(position);
    if (!header || header->sequence != sequence ||
        !read_retry(sector_of(position) + 1, payload.first(whole_sectors(header->size))) ||
        crc32(payload.first(header->size)) != header->payload_crc) {
        return std::nullopt;
    }
    return header;
}

// Number of the next chunk to write. Overwrites only what is known to be worthless: a chunk that
// cannot be read right now may belong to a finished recording, so it is left alone.
std::optional<uint64_t> Store::find_next()
{
    uint64_t next = 0;
    if (const std::optional<uint64_t> found = find_newest()) {
        const uint32_t errors = read_errors_;
        if (!load(*found, buffer_) && read_errors_ == errors) {
            return found;  // its payload is wrong, so nobody misses it
        }
        next = *found + 1;
    }
    for (uint32_t skipped = 0; skipped <= MAX_UNREADABLE; ++skipped, ++next) {
        const uint32_t errors = read_errors_;
        const std::optional<Header> header = header_at(static_cast<uint32_t>(next % chunks_));
        if (header && header->sequence >= next) {
            return std::nullopt;  // hidden from the search by a read error that has passed
        }
        if (read_errors_ == errors) {
            return next;
        }
    }
    return std::nullopt;
}

// A disturbance that comes or goes during the search could hide the newest chunks and leave
// their places free to write. So after read errors two searches in a row must agree.
std::optional<uint64_t> Store::find_next_surely()
{
    std::optional<uint64_t> before;
    for (int search = 0; search < SEARCHES; ++search) {
        const uint32_t errors = read_errors_;
        const std::optional<uint64_t> next = find_next();
        if (next && (read_errors_ == errors || next == before)) {
            return next;
        }
        before = next;
    }
    return std::nullopt;
}

Opened Store::open()
{
    open_ = recording_ = false;
    read_errors_ = 0;
    const uint64_t sectors = device_.sectors();
    if (sectors < 2) {
        return Opened::read_failed;
    }
    const std::array<uint64_t, 2> places{0, sectors - 1};
    std::array<std::array<uint8_t, SUPER_CRC + 4>, 2> copies{};
    std::array<Super, 2> state{};
    std::array<bool, 2> answered{};
    for (size_t i = 0; i < places.size(); ++i) {
        answered[i] = read_retry(places[i], sector_);
        state[i] = answered[i] ? check_super(sector_) : Super::damaged;
        std::copy_n(sector_.begin(), copies[i].size(), copies[i].begin());
    }
    if (state[0] == Super::newer || state[1] == Super::newer) {
        return Opened::newer;
    }
    // format() writes the first copy first, so it is the current one whenever it is valid.
    const size_t good = state[0] == Super::valid ? 0 : 1;
    if (state[good] != Super::valid) {
        if (!answered[0] || !answered[1]) {
            return Opened::read_failed;
        }
        return state[0] == Super::missing && state[1] == Super::missing ? Opened::unformatted
                                                                        : Opened::damaged;
    }
    store_id_ = get<uint32_t>(copies[good], 8);
    chunk_sectors_ = get<uint32_t>(copies[good], 12);
    first_sector_ = get<uint32_t>(copies[good], 16);
    chunks_ = chunks_on(sectors, chunk_sectors_, first_sector_);
    if (chunks_ == 0) {
        return Opened::wrong_size;
    }
    if (buffer_.size() < chunk_bytes()) {
        return Opened::buffer_too_small;
    }
    const std::optional<uint64_t> next = find_next_surely();
    // The search ends with a chunk that was read, so a device that stopped answering does not look
    // like an empty store.
    if (!next) {
        return Opened::read_failed;
    }
    next_ = *next;
    const size_t other = 1 - good;
    if (!answered[other] || copies[0] != copies[1]) {
        sector_.fill(0);
        std::copy(copies[good].begin(), copies[good].end(), sector_.begin());
        const bool repaired = device_.write(places[other], sector_) && device_.sync();
        // The copy of an earlier store must not stay: should this one become unreadable one day,
        // the earlier store would come back and write over the recordings of this one.
        if (!repaired && state[other] == Super::valid) {
            return Opened::damaged;
        }
    }
    open_ = true;
    return Opened::ok;
}

Result Store::format(uint32_t store_id, uint32_t chunk_sectors, uint32_t first_sector)
{
    if (recording_) {
        return Result::busy;
    }
    const uint64_t sectors = device_.sectors();
    if (store_id == 0 || chunks_on(sectors, chunk_sectors, first_sector) == 0 ||
        buffer_.size() < size_t{chunk_sectors} * sector_bytes) {
        return Result::invalid;
    }
    // With the same id the chunks of the store before would come back.
    for (const uint64_t place : {uint64_t{0}, sectors - 1}) {
        if (read_retry(place, sector_) && check_super(sector_) == Super::valid &&
            get<uint32_t>(sector_, 8) == store_id) {
            return Result::invalid;
        }
    }
    open_ = false;
    sector_.fill(0);
    put<uint32_t>(sector_, 0, SUPER_MAGIC);
    put<uint16_t>(sector_, 4, layout);
    put<uint32_t>(sector_, 8, store_id);
    put<uint32_t>(sector_, 12, chunk_sectors);
    put<uint32_t>(sector_, 16, first_sector);
    put<uint32_t>(sector_, SUPER_CRC, crc32(std::span<const uint8_t>(sector_).first(SUPER_CRC)));
    for (const uint64_t place : {uint64_t{0}, sectors - 1}) {
        if (!device_.write(place, sector_) || !device_.sync()) {
            return Result::write_failed;
        }
    }
    return open() == Opened::ok ? Result::ok : Result::write_failed;
}

Result Store::begin(const Meta &meta)
{
    if (!open_) {
        return Result::not_open;
    }
    if (recording_) {
        return Result::busy;
    }
    recording_ = true;
    truncated_ = false;
    first_ = next_;
    filled_ = 0;
    previous_ = 0;
    meta_ = meta;
    return Result::ok;
}

// One bad place must not block the ring, also when the node restarts after every recording. So
// the first chunk of a recording moves on to the next position until one accepts it. A position
// that refused has no new header, so after a failure the list stays. The payload of the oldest
// recordings may be damaged where the device took a part of the data; read() reports it.
Result Store::write_chunk(uint16_t flags)
{
    const uint64_t begin = next_;
    const uint32_t tries = next_ == first_ ? std::min(WRITE_TRIES, chunks_ / 2) : 1;
    for (uint32_t i = 0; i < tries; ++i) {
        if (tries > 1) {
            first_ = next_;
        }
        const Written written = write_at_next(flags);
        if (written == Written::ok) {
            ++next_;
            filled_ = 0;
            return Result::ok;
        }
        if (written == Written::unclear) {
            recording_ = false;
            ++next_;  // the header may be there
            return Result::write_failed;
        }
        if (written == Written::no_sync) {
            break;  // not the fault of the place
        }
        ++next_;
    }
    recording_ = false;
    next_ = begin;
    return Result::write_failed;
}

// The payload first, the header only once the payload is safe. So a header on the device always
// has its payload, and a place that refuses the payload keeps no trace of the attempt.
Store::Written Store::write_at_next(uint16_t flags)
{
    const std::span<uint8_t> chunk = buffer_.first(chunk_bytes());
    const std::span<uint8_t> header = chunk.first(sector_bytes);
    const std::span<uint8_t> payload = chunk.subspan(sector_bytes);
    std::ranges::fill(header, uint8_t{0});
    put<uint32_t>(header, 0, CHUNK_MAGIC);
    put<uint16_t>(header, 4, layout);
    put<uint16_t>(header, 6, flags);
    put<uint32_t>(header, 8, store_id_);
    put<uint64_t>(header, 12, next_);
    put<uint32_t>(header, 20, static_cast<uint32_t>(next_ - first_));
    put<uint32_t>(header, 24, static_cast<uint32_t>(filled_));
    put<uint32_t>(header, 28, previous_);
    put<uint32_t>(header, 32, crc32(payload.first(filled_)));
    std::copy(meta_.begin(), meta_.end(), header.begin() + 36);
    const uint32_t crc = crc32(header.first(CHUNK_CRC));
    put<uint32_t>(header, CHUNK_CRC, crc);

    const size_t used = whole_sectors(filled_);
    std::ranges::fill(payload.subspan(filled_, used - filled_), uint8_t{0});
    const uint32_t position = static_cast<uint32_t>(next_ % chunks_);
    if (!device_.write(sector_of(position) + 1, payload.first(used))) {
        return Written::refused;
    }
    if (!device_.sync()) {
        return Written::no_sync;
    }
    if (!device_.write(sector_of(position), header)) {
        const uint32_t errors = read_errors_;
        const std::optional<Header> there = header_at(position);
        const bool old = read_errors_ == errors && !(there && there->sequence == next_);
        return old ? Written::refused : Written::unclear;
    }
    if (!device_.sync()) {
        return Written::unclear;
    }
    previous_ = crc;
    return Written::ok;
}

Result Store::append(std::span<const uint8_t> data)
{
    if (!recording_) {
        return Result::not_open;
    }
    while (!data.empty()) {
        if (truncated_) {
            return Result::too_long;
        }
        if (filled_ == payload_bytes()) {
            // Written only when more data follows, so that finish() can mark the last chunk. One
            // position stays free of listed chunks, hence chunks_ - 1 per recording at most.
            if (next_ - first_ + 2 > chunks_ - 1) {
                truncated_ = true;
                return Result::too_long;
            }
            if (const Result result = write_chunk(0); result != Result::ok) {
                return result;
            }
        }
        const size_t count = std::min(data.size(), payload_bytes() - filled_);
        std::memcpy(buffer_.data() + sector_bytes + filled_, data.data(), count);
        filled_ += count;
        data = data.subspan(count);
    }
    return Result::ok;
}

Result Store::finish()
{
    if (!recording_) {
        return Result::not_open;
    }
    if (filled_ == 0) {
        recording_ = false;
        return Result::empty;
    }
    const Result result = write_chunk(truncated_ ? FLAG_LAST | FLAG_TRUNCATED : FLAG_LAST);
    recording_ = false;
    return result;
}

void Store::abandon()
{
    recording_ = false;
}

// The newest recording that ends before chunk `end`.
std::optional<Info> Store::walk(uint64_t end)
{
    while (open_ && end > oldest()) {
        --end;
        const std::optional<Header> header = header_at(static_cast<uint32_t>(end % chunks_));
        if (!header || header->sequence != end) {
            continue;  // damaged or skipped
        }
        const uint64_t first = end - header->index;
        if (first < oldest()) {
            return std::nullopt;  // its start is overwritten, and everything before it as well
        }
        Info info;
        info.first = first;
        info.chunks = header->index + 1;
        info.bytes = uint64_t{header->index} * payload_bytes() + header->size;
        info.complete = (header->flags & FLAG_LAST) != 0;
        info.truncated = (header->flags & FLAG_TRUNCATED) != 0;
        info.meta = header->meta;
        return info;
    }
    return std::nullopt;
}

std::optional<Info> Store::newest()
{
    return walk(recording_ ? first_ : next_);
}

std::optional<Info> Store::older(const Info &info)
{
    return walk(std::min(info.first, next_));
}

Read Store::read(const Info &info, uint32_t index, std::span<uint8_t> payload,
                 std::span<const uint8_t> &data)
{
    data = {};
    const uint64_t sequence = info.first + index;
    if (!open_ || index >= info.chunks || info.first < oldest() || sequence >= next_) {
        return Read::gone;
    }
    if (payload.size() < payload_bytes()) {
        return Read::damaged;
    }
    // The checksum of the header before ties the chunk to this recording: after damage an older
    // recording with the same first number could lie behind it.
    uint32_t previous = 0;
    if (index > 0) {
        const std::optional<Header> before =
            header_at(static_cast<uint32_t>((sequence - 1) % chunks_));
        if (!before || before->sequence != sequence - 1) {
            return Read::damaged;
        }
        previous = before->crc;
    }
    const std::optional<Header> header = load(sequence, payload);
    if (!header || header->index != index || header->previous != previous ||
        header->meta != info.meta) {
        return Read::damaged;
    }
    data = payload.first(header->size);
    return Read::ok;
}

const char *name(Opened opened)
{
    switch (opened) {
        case Opened::ok:
            return "ok";
        case Opened::unformatted:
            return "unformatted";
        case Opened::damaged:
            return "damaged";
        case Opened::newer:
            return "newer";
        case Opened::wrong_size:
            return "wrong size";
        case Opened::buffer_too_small:
            return "buffer too small";
        case Opened::read_failed:
            return "read failed";
    }
    return "?";
}

const char *name(Result result)
{
    switch (result) {
        case Result::ok:
            return "ok";
        case Result::not_open:
            return "not open";
        case Result::busy:
            return "busy";
        case Result::empty:
            return "empty";
        case Result::too_long:
            return "too long";
        case Result::write_failed:
            return "write failed";
        case Result::invalid:
            return "invalid";
    }
    return "?";
}

}  // namespace recording_store
