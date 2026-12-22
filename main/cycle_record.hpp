#pragma once

#include <array>
#include <cstddef>
#include <cstdint>

#include "cycle.hpp"

// Binary forms of the cycle result: the 0xE7 frame of the data port and the compact status
// for LoRa. Layouts: docs/firmware/can-edge-protocol.md and docs/firmware/zyklusergebnis.md.
namespace cycle {

inline constexpr size_t fixed_body_bytes = 236;
// Optional sections: ID (u8), version (u8), length of the data (u16), data.
inline constexpr size_t section_header_bytes = 4;
namespace section_id {
inline constexpr uint8_t bearing = 1;
}  // namespace section_id
inline constexpr uint8_t bearing_section_version = 1;
inline constexpr size_t bearing_head_bytes = 32;
inline constexpr size_t bearing_axis_bytes = 8;  // before the lines of the axis
inline constexpr size_t bearing_line_bytes = 12;
constexpr size_t bearing_section_bytes(size_t axes)
{
    return section_header_bytes + bearing_head_bytes +
           axes * (bearing_axis_bytes + bearing_components * bearing_line_bytes);
}
inline constexpr size_t max_frame_bytes = 7 + 24 + fixed_body_bytes + 2 + 2 * (max_bands + 1) +
                                          4 * 3 * max_bands +
                                          max_bearings * bearing_section_bytes(3);
inline constexpr size_t status_bytes = 45;

// Writes the frame into `buffer`. Returns its size, or 0 if it does not fit or if a reader would
// have to refuse it: a repeated bearing number, or an axis that is unknown or repeated.
size_t encode_frame(const Result &result, uint8_t *buffer, size_t capacity);

enum class DecodeError { none, envelope, crc, type, length, layout, section };

// Decodes one complete frame. Skips sections with an unknown ID or version and fields that a
// later node adds to the fixed part or to a known section. The section list must fill the body
// exactly, and every bearing section must be valid and have its own number, also those beyond
// max_bearings. `out` changes only on success.
DecodeError decode_frame(const uint8_t *frame, size_t size, Result &out);

// Compact status, big-endian, scaled and saturating. Not available: u8 0xFF, u16 0xFFFF,
// i16 0x7FFF.
std::array<uint8_t, status_bytes> encode_status(const Result &result);

}  // namespace cycle
