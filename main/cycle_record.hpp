#pragma once

#include <array>
#include <cstddef>
#include <cstdint>

#include "cycle.hpp"

// Binary forms of the cycle result: the 0xE7 frame of the data port and the compact status
// for LoRa. Layouts: docs/firmware/zyklusergebnis.md, sections 3 and 4.
namespace cycle {

inline constexpr size_t fixed_body_bytes = 236;
inline constexpr size_t max_frame_bytes =
    7 + 24 + fixed_body_bytes + 2 + 2 * (max_bands + 1) + 4 * 3 * max_bands;
inline constexpr size_t status_bytes = 45;

// Writes the frame into `buffer`. Returns its size, or 0 if it does not fit.
size_t encode_frame(const Result &result, uint8_t *buffer, size_t capacity);

enum class DecodeError { none, envelope, crc, type, length, layout };

// Decodes one complete frame. A body longer than the known layout is accepted; the extra
// bytes are later sections.
DecodeError decode_frame(const uint8_t *frame, size_t size, Result &out);

// Compact status, big-endian, scaled and saturating. Not available: u8 0xFF, u16 0xFFFF,
// i16 0x7FFF.
std::array<uint8_t, status_bytes> encode_status(const Result &result);

}  // namespace cycle
