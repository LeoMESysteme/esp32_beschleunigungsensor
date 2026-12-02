#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <string_view>

namespace gsvmulti {

using Line = std::array<char, 35>;

constexpr void write_digits(char *end, size_t count, uint32_t value)
{
    while (count-- != 0) {
        *--end = static_cast<char>('0' + value % 10);
        value /= 10;
    }
}

constexpr Line format(const std::array<int16_t, 3> &xyz)
{
    Line line{};
    line[0] = '%';
    for (size_t axis = 0; axis < xyz.size(); ++axis) {
        char *field = line.data() + 1 + axis * 11;
        // The +/-2 g gain is 61 micro-g/count. Use integer arithmetic for all decimal digits.
        const int32_t micro_g = static_cast<int32_t>(xyz[axis]) * 61;
        const uint32_t magnitude = micro_g < 0 ? -micro_g : micro_g;
        field[0] = micro_g < 0 ? '-' : '+';
        field[6] = '.';
        write_digits(field + 6, 5, magnitude / 1000);
        write_digits(field + 10, 3, magnitude % 1000);
    }
    line[11] = ';';
    line[22] = ';';
    line[33] = '\r';
    line[34] = '\n';
    return line;
}

inline constexpr Line example = format({1, -2, 16384});
static_assert(std::string_view(example.data(), example.size()) ==
              "%+00000.061;-00000.122;+00999.424\r\n");
inline constexpr Line limits = format({-32768, 32767, 0});
static_assert(std::string_view(limits.data(), limits.size()) ==
              "%-01998.848;+01998.787;+00000.000\r\n");

}  // namespace gsvmulti
