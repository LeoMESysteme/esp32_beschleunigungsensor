#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <optional>
#include <span>

// Ring of recordings on a block device such as the SD NAND of carrier Rev A. When it is full,
// the newest recording takes the place of the oldest. No file system: the device holds two
// superblocks and a ring of equal chunks, each with its own header and checksums. Free of
// ESP-IDF calls so that the host test (tests/recording_store_test.cpp) runs the real code.
//
// Chunks are numbered from 0 without end. Chunk s lies at position s mod chunks(), so its place
// follows from its number and nothing but the chunks themselves is ever updated. A chunk is
// written once, payload before header, and synced before the next one starts. A power loss can
// therefore damage only the chunk being written, and its position never belongs to a recording that
// is still listed. Design, limits and open points: docs/firmware/recording-store.md
//
// Not thread-safe: one task owns the store. Compiled, not connected to a driver yet.
namespace recording_store {

inline constexpr uint16_t layout = 1;  // layout number of superblocks and chunk headers
inline constexpr size_t sector_bytes = 512;
inline constexpr uint32_t min_chunks = 16;
inline constexpr uint32_t max_chunk_sectors = 256;
inline constexpr size_t meta_bytes = 64;

// What the caller stores with a recording, for example time, reason, sample rate and settings
// revision. Opaque here. Every chunk carries it, so an interrupted recording keeps it.
using Meta = std::array<uint8_t, meta_bytes>;

class Device {
public:
    virtual ~Device() = default;
    virtual uint64_t sectors() const = 0;
    // Whole sectors only. False on any failure.
    virtual bool read(uint64_t sector, std::span<uint8_t> out) = 0;
    // After false or before sync() the sectors may hold the old data, the new data or neither.
    virtual bool write(uint64_t sector, std::span<const uint8_t> data) = 0;
    // True once everything written before survives a power loss.
    virtual bool sync() = 0;
};

enum class Opened : uint8_t {
    ok,
    unformatted,       // no superblock was ever written
    damaged,           // no valid superblock, or the copy of an earlier store cannot be replaced
    newer,             // written by a newer layout
    wrong_size,        // the superblock does not fit this device
    buffer_too_small,  // the buffer cannot hold one chunk of this store
    read_failed,       // the device does not answer reliably, nothing was changed
};

enum class Result : uint8_t {
    ok,
    not_open,  // the store is not open, or no recording is
    busy,      // a recording is open
    empty,     // finish() without data, nothing stored
    too_long,  // the recording fills the whole ring; the rest was dropped, finish() still works
    write_failed,
    invalid,  // arguments of format()
};

enum class Read : uint8_t { ok, gone, damaged };

struct Info {
    uint64_t first = 0;  // number of the first chunk, unique in the list
    uint32_t chunks = 0;
    uint64_t bytes = 0;
    bool complete = false;   // has its last chunk. Only read() tells whether every chunk is good
    bool truncated = false;  // stopped at the size of the ring
    Meta meta{};
};

class Store {
public:
    // `buffer` holds the chunk being filled and must outlive the store. One chunk is enough.
    Store(Device &device, std::span<uint8_t> buffer) : device_(device), buffer_(buffer) {}

    // Finds the newest chunk. Writes nothing, except to restore a damaged superblock copy.
    Opened open();
    // Starts an empty store and opens it. `store_id` tells chunks of this store from older ones
    // and must be a new random number, not 0. All earlier recordings are lost. Never called by
    // open(): the caller decides. `first_sector` is the start of the ring.
    Result format(uint32_t store_id, uint32_t chunk_sectors, uint32_t first_sector);

    Result begin(const Meta &meta);
    Result append(std::span<const uint8_t> data);
    // After ok the recording survives a power loss.
    Result finish();
    // Leaves the chunks written so far as an incomplete recording.
    void abandon();

    // Recordings from new to old. The open recording is not listed.
    std::optional<Info> newest();
    std::optional<Info> older(const Info &info);
    // Reads chunk `index` of a recording into `payload` (at least payload_bytes()). `data` is the
    // used part of it.
    Read read(const Info &info, uint32_t index, std::span<uint8_t> payload,
              std::span<const uint8_t> &data);

    size_t chunk_bytes() const
    {
        return size_t{chunk_sectors_} * sector_bytes;
    }
    size_t payload_bytes() const  // per chunk
    {
        return chunk_bytes() - sector_bytes;
    }
    uint32_t chunks() const
    {
        return chunks_;
    }
    uint64_t next() const  // number of the next chunk
    {
        return next_;
    }
    bool full_scan() const  // the last open() had to read every header
    {
        return full_scan_;
    }

private:
    enum class Written : uint8_t { ok, refused, no_sync, unclear };
    struct Header {
        uint64_t sequence = 0;
        uint32_t index = 0;     // within the recording
        uint32_t size = 0;      // payload bytes
        uint32_t previous = 0;  // checksum of the header before, 0 for the first chunk
        uint32_t payload_crc = 0;
        uint32_t crc = 0;
        uint16_t flags = 0;
        Meta meta{};
    };

    uint64_t sector_of(uint32_t position) const
    {
        return first_sector_ + uint64_t{position} * chunk_sectors_;
    }
    uint64_t oldest() const
    {
        return next_ + 1 > chunks_ ? next_ + 1 - chunks_ : 0;
    }
    bool read_retry(uint64_t sector, std::span<uint8_t> out);
    std::optional<Header> decode(std::span<const uint8_t> sector, uint32_t position) const;
    std::optional<Header> header_at(uint32_t position);
    bool reaches(uint32_t position, uint64_t sequence);
    bool newer_behind(uint64_t sequence, uint32_t offset);
    bool is_edge(uint64_t sequence, uint32_t offset);
    std::optional<uint64_t> find_newest();
    std::optional<uint64_t> find_next();
    std::optional<uint64_t> find_next_surely();
    std::optional<Header> load(uint64_t sequence, std::span<uint8_t> payload);
    std::optional<Info> walk(uint64_t end);
    Result write_chunk(uint16_t flags);
    Written write_at_next(uint16_t flags);

    Device &device_;
    std::span<uint8_t> buffer_;
    alignas(16) std::array<uint8_t, sector_bytes> sector_{};
    bool open_ = false;
    uint32_t store_id_ = 0;
    uint32_t chunk_sectors_ = 0;
    uint32_t first_sector_ = 0;
    uint32_t chunks_ = 0;
    uint64_t next_ = 0;

    std::optional<uint64_t> newest_seen_;  // highest chunk number met during open()
    uint32_t read_errors_ = 0;
    bool full_scan_ = false;

    bool recording_ = false;
    bool truncated_ = false;
    uint64_t first_ = 0;
    size_t filled_ = 0;  // payload bytes waiting in buffer_
    uint32_t previous_ = 0;
    Meta meta_{};
};

// CRC-32 (IEEE 802.3, as zlib).
uint32_t crc32(std::span<const uint8_t> data);
const char *name(Opened opened);
const char *name(Result result);

}  // namespace recording_store
