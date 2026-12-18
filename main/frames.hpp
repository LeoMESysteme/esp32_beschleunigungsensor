#pragma once

#include <array>
#include <bit>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <type_traits>

// Data port frame format, modelled on the GSV-32 binary protocol:
// 0xAA, type (u8), payload length (u16), payload, CRC-16/MODBUS over type, length and
// payload (u16), 0x85. All integers are big-endian. Every payload starts with the common
// header: configuration number (u32), sequence (u32), sample index (u64), uptime in us (u64).
namespace frames {

inline constexpr uint8_t prefix = 0xAA;
inline constexpr uint8_t suffix = 0x85;
inline constexpr uint8_t protocol_version = 1;
inline constexpr uint8_t monitoring_info_version = 2;
inline constexpr uint8_t monitoring_profile = 1;
inline constexpr size_t envelope_bytes = 7;
inline constexpr size_t header_bytes = 24;

// Provisional type numbers. Check them against the GSV-32 type table before the
// gateway depends on them. GSV-32 uses 0xF0 for its measurement frame.
enum class Type : uint8_t {
    info = 0xE0,
    raw = 0xE1,
    stats = 0xE2,
    spectrum = 0xE3,
    status = 0xE4,
    error = 0xE5,
    event = 0xE6,
    cycle = 0xE7,  // draft, docs/firmware/zyklusergebnis.md
};

namespace detail {

constexpr std::array<uint16_t, 256> make_crc_table()
{
    std::array<uint16_t, 256> table{};
    for (uint32_t byte = 0; byte < table.size(); ++byte) {
        uint16_t crc = static_cast<uint16_t>(byte);
        for (int bit = 0; bit < 8; ++bit) {
            crc = (crc & 1) ? static_cast<uint16_t>((crc >> 1) ^ 0xA001) : crc >> 1;
        }
        table[byte] = crc;
    }
    return table;
}

inline constexpr auto crc_table = make_crc_table();

}  // namespace detail

constexpr uint16_t crc16(const uint8_t *data, size_t size)
{
    uint16_t crc = 0xFFFF;
    for (size_t i = 0; i < size; ++i) {
        crc = static_cast<uint16_t>((crc >> 8) ^ detail::crc_table[(crc ^ data[i]) & 0xFF]);
    }
    return crc;
}

// Check value of CRC-16/MODBUS.
inline constexpr std::array<uint8_t, 9> crc_check_input{'1', '2', '3', '4', '5',
                                                        '6', '7', '8', '9'};
static_assert(crc16(crc_check_input.data(), crc_check_input.size()) == 0x4B37);

struct Header {
    uint32_t config_number;
    uint32_t sequence;
    uint64_t sample_index;
    uint64_t timestamp_us;
};

// Builds one frame in a caller-owned buffer.
class Writer {
public:
    Writer(uint8_t *buffer, size_t capacity) : buffer_(buffer), capacity_(capacity) {}

    void begin(Type type, const Header &header)
    {
        size_ = 0;
        overflow_ = false;
        put(prefix);
        put(static_cast<uint8_t>(type));
        put(static_cast<uint16_t>(0));  // length, set in finish()
        put(header.config_number);
        put(header.sequence);
        put(header.sample_index);
        put(header.timestamp_us);
    }

    template <typename T>
    void put(T value)
    {
        if constexpr (std::is_same_v<T, float>) {
            put(std::bit_cast<uint32_t>(value));
        } else {
            using U = std::make_unsigned_t<T>;
            const U bits = static_cast<U>(value);
            if (size_ + sizeof(U) > capacity_) {
                overflow_ = true;
                return;
            }
            for (size_t byte = sizeof(U); byte-- > 0;) {
                buffer_[size_++] = static_cast<uint8_t>(bits >> (8 * byte));
            }
        }
    }

    void bytes(const void *data, size_t size)
    {
        if (size_ + size > capacity_) {
            overflow_ = true;
            return;
        }
        std::memcpy(buffer_ + size_, data, size);
        size_ += size;
    }

    // Returns the frame size, or 0 if the frame did not fit.
    size_t finish()
    {
        const size_t payload = size_ - 4;
        if (overflow_ || payload > 0xFFFF || size_ + 3 > capacity_) {
            return 0;
        }
        buffer_[2] = static_cast<uint8_t>(payload >> 8);
        buffer_[3] = static_cast<uint8_t>(payload);
        const uint16_t crc = crc16(buffer_ + 1, size_ - 1);
        buffer_[size_++] = static_cast<uint8_t>(crc >> 8);
        buffer_[size_++] = static_cast<uint8_t>(crc);
        buffer_[size_++] = suffix;
        return size_;
    }

private:
    uint8_t *buffer_;
    size_t capacity_;
    size_t size_ = 0;
    bool overflow_ = false;
};

}  // namespace frames
