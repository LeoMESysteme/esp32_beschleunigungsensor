#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <span>
#include <string_view>

#include "monitor.hpp"
#include "processing.hpp"
#include "xyz_capture.hpp"

// What the node can do, how it is set and what it is doing, for the shell and for programs.
// Both get the same values from the same code, as text or as one line of JSON.
// docs/xyz-setup-protocol.md is the specification and tests/fixtures/xyz_setup_v1.json has one
// example per message.
//
// This version only reads. No request starts a capture, changes a setting or writes flash.
namespace setup {

inline constexpr int protocol_version = 1;
inline constexpr size_t reply_bytes = 8192;

// Every setting the node reports, with the values it would have from one source.
struct Values {
    uint8_t range_g;
    uint32_t spectrum_interval_s;
    monitor::Settings monitor;
    int spi_clock_hz;
    bool spi_dma;
    bool resampler_dsp;
    const char *mode;
    const char *output;
};

struct Value {
    enum class Type : uint8_t { none, boolean, number, text };
    Type type = Type::none;
    double number = 0;
    const char *text = nullptr;

    constexpr Value() = default;
    constexpr Value(bool value) : type(Type::boolean), number(value ? 1 : 0) {}
    constexpr Value(double value) : type(Type::number), number(value) {}
    constexpr Value(const char *value) : type(value ? Type::text : Type::none), text(value) {}
    bool operator==(const Value &other) const;
};

enum class Kind : uint8_t { boolean, integer, number, choice };
// When a changed value applies at the earliest.
enum class Effect : uint8_t { fixed, now, next_window, next_capture };

struct Field {
    const char *key;
    Kind kind;
    const char *unit;  // nullptr for none
    Value min;         // none: no limit
    Value max;
    std::span<const Value> options;
    bool transferable;  // may be copied to another node with a profile
    bool sensor;        // needs a recognised sensor
    Effect effect;      // fixed: the firmware does not let anyone change it
    Value (*get)(const Values &);
};

std::span<const Field> all_fields();

// Holds the collected state and the reply. One caller at a time, static storage.
class Service {
public:
    // Answers one JSON request with one line of JSON. `end` is appended, for example a line end
    // and a prompt. The reply stays valid until the next call.
    std::string_view request(std::string_view json, std::string_view end = {},
                             std::span<const Field> fields = all_fields());
    // The same content as text for a terminal. `operation` is describe, read or status, anything
    // else returns an empty view.
    std::string_view text(std::string_view operation, std::string_view end = {},
                          std::span<const Field> fields = all_fields());

private:
    struct State {
        capture::Snapshot capture;
        capture::State capture_state;
        monitor::Status monitor;
        bool has_trigger;
        monitor::Event trigger;
        bool has_window;
        processing::WindowStats window;
        Values set;
        Values active;
        bool spectrum_known;
    };

    void collect();
    State state_{};
    std::array<char, reply_bytes> reply_{};

    friend class Renderer;
};

}  // namespace setup
