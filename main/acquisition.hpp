#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <optional>
#include <string_view>

#include "xyz_capture.hpp"

// Who owns the capture and who receives its data. The data stream task holds the only Arbiter,
// tells it what happens and carries out the decisions it returns. Free of ESP-IDF calls, so that
// tests/preview_session_test.cpp runs the real code.
//
// One capture runs at a time and has exactly one owner:
// - classic: a program on the data port (USB or TCP) outside the setup. It starts the capture
//   when it connects and ends it when it leaves, as before.
// - autonomous: the node itself, after a manual start or opt-in at boot. Only an explicit stop
//   ends it: after a capture error it starts again, see restart(). It always uses the
//   monitoring profile, which keeps no raw ring that could fill up.
// - preview: a preview.start of the setup protocol when no capture ran.
// - gsvmulti: the GSVmulti text stream (shell stream on). Its mode refuses every other owner,
//   so nothing joins or takes it.
// A stream that finds a running capture of another owner joins it: it starts nothing, and its
// end stops nothing. An owner change never restarts a capture: the autonomous detection takes
// over a running monitoring capture, and a joined stream takes over when the autonomous detection
// stops. The capture epoch counts capture starts since boot and never changes while a capture
// runs, so a preview that comes and goes leaves sample sequence, learned band and open event
// alone.
//
// The USB data port carries a preview only when a connection claims it: preview.start reserves
// the preview for reservation_us and returns a random token, and the connection that sends the
// claim line "PREVIEW <token>" in that time becomes the preview. Every other connection is a
// classic program, as before, also while a preview is reserved.
namespace acquisition {

enum class Owner : uint8_t { none, classic, autonomous, preview, gsvmulti };
const char *name(Owner owner);  // nullptr for none

// What the open data port is used for. setup: claimed for a preview; it stays so after the
// preview ended, without data and taking only a new claim, until the port closes.
enum class Stream : uint8_t { none, classic, setup };

enum class Phase : uint8_t { none, reserved, streaming };
const char *name(Phase phase);  // nullptr for none

const char *name(capture::Profile profile);  // "full" or "monitoring"

inline constexpr int64_t reservation_us = 10'000'000;  // from preview.start to the open port
// A preview that takes no byte this long ends. So does a program that joined the autonomous
// capture, once that capture has ended.
inline constexpr int64_t stall_us = 5'000'000;
// Wait before the autonomous detection starts again after a capture error. Doubles with every
// error up to the maximum, and begins anew once a capture has run for restart_max_us.
inline constexpr int64_t restart_min_us = 1'000'000;
inline constexpr int64_t restart_max_us = 60'000'000;
inline constexpr size_t id_bytes = 32;
inline constexpr size_t token_bytes = 8;  // hex digits of the claim token
using Token = std::array<char, token_bytes + 1>;

// What the node allows when a request arrives.
struct Conditions {
    bool ready = true;             // the saved settings are restored
    const char *sensor = nullptr;  // why no capture can start, nullptr when one can
    bool gsvmulti = false;         // data.mode gsvmulti
    bool tcp = false;              // data.output tcp
    capture::Profile mode_profile = capture::Profile::full;  // profile of data.mode
};

enum class Result : uint8_t { ok, busy, unavailable, not_owner };
const char *name(Result result);  // the error of the setup protocol, nullptr for ok

struct Reply {
    Result result = Result::ok;
    Owner owner = Owner::none;     // busy, not_owner: who holds what the request needs
    const char *next = nullptr;    // busy, not_owner: "wait" or "preview.start"
    const char *reason = nullptr;  // unavailable: "restoring", "gsvmulti", "tcpOutput" or the
                                   // sensor problem. busy with owner none: "queueFull", the
                                   // request queue of the data task had no free slot
    std::optional<capture::Profile> profile;  // busy with next preview.start: the one allowed
    Token token{};  // preview.start, ok: what the connection must send to claim the preview
};

// What the data task does after an event, in this order: stop or start the capture, then begin
// or end the stream on the data port.
struct Decision {
    enum class Capture : uint8_t { none, start, stop };
    // own: the stream begins with the capture just started, only if the start succeeded.
    // join: the stream begins on the running capture. end: the stream sends no further frame
    // and finishes the one it is sending. abandon: the same, but drops the frame being sent.
    enum class Stream : uint8_t { none, own, join, end, abandon };
    Capture capture = Capture::none;
    capture::Profile profile = capture::Profile::full;
    Stream stream = Stream::none;
};

struct Snapshot {
    Owner owner = Owner::none;  // of the capture, also while it starts or stops
    capture::Profile profile = capture::Profile::full;
    bool running = false;  // started and not yet released
    uint32_t epoch = 0;    // capture starts since boot
    Stream stream = Stream::none;
    Phase preview = Phase::none;
    capture::Profile preview_profile = capture::Profile::full;
    bool preview_shared = false;       // the preview joined a capture of another owner
    uint32_t preview_losses = 0;       // frames previews did not get because they fell behind
    uint32_t previews_stalled = 0;     // previews ended because they took nothing for stall_us
    uint32_t errors = 0;               // autonomous captures ended by an error since boot
    const char *last_error = nullptr;  // the reason of the last one, nullptr for none
    bool restarting = false;           // the autonomous detection waits to start again
};

class Arbiter {
public:
    // One startup decision after restore, before servicing the data port. While the sensor is
    // still initialising, an enabled start waits for a later call. `reply`, when given, receives
    // the answer of the autonomous start once it was tried.
    bool boot_pending() const
    {
        return boot_pending_;
    }
    Decision after_restore(const Conditions &now, bool enabled, Reply *reply = nullptr);

    // ---- Requests, through the command queue of the data task ---------------------------
    // Reserves a preview for the connection that claims it with `token`, a fresh random value
    // of the data task. `wish` is the profile the client asks for; without one it gets the
    // running capture or the profile of data.mode. The same id while that preview lives repeats
    // the reply with the first token. Starts nothing; `decision` stays empty.
    Reply preview_start(std::string_view id, std::optional<capture::Profile> wish,
                        const Conditions &now, int64_t now_us, std::string_view token,
                        Decision &decision);
    // Ends only the preview with this id. Without a preview it is ok, so a lost reply can be
    // repeated. Ends the capture only when it was started for this preview alone.
    Reply preview_stop(std::string_view id, Decision &decision);
    // Starts the autonomous detection in the monitoring profile, or takes over a running
    // monitoring capture. Repeating it is ok.
    Reply autonomous_start(const Conditions &now, Decision &decision);
    // Stops the autonomous capture, or hands it to the stream that joined it.
    Reply autonomous_stop(Decision &decision);

    // Starts the autonomous detection again after its capture ended by an error. Call it in
    // every pass while restarting(). `tried` tells that a wait has passed and a start was
    // attempted. It waits for the end of a capture that a program or a preview has started
    // meanwhile: taking it over would change what STOP does without the program knowing.
    Decision restart(const Conditions &now, int64_t now_us, bool &tried);
    bool restarting() const
    {
        return restarting_;
    }

    // ---- The data port ------------------------------------------------------------------
    // Every new connection starts as a classic program.
    Decision port_opened(int64_t now_us);
    // The claim line of a connection. `taken` is false, and nothing changes, unless a preview
    // is reserved with this token and the connection carries no classic session. A taken claim
    // begins the preview, or waits for a capture that is still stopping (see tick()).
    Decision claim(std::string_view token, int64_t now_us, bool &taken);
    Decision port_closed();
    // A classic program wants a session: after the wait with the profile of data.mode, or with
    // START, FULL or MONITOR. Nothing while an earlier capture still ends.
    Decision classic_session(capture::Profile profile);
    // STOP from a classic program: stops its own capture. A joined stream ends after a final
    // STATUS of the running capture, which the data task sends itself.
    Decision classic_stop();
    // Output of a preview: `waiting` when a frame waits for the port, `progress` when bytes went
    // out. A preview that makes no progress for stall_us ends and is counted.
    Decision preview_output(bool waiting, bool progress, int64_t now_us);
    void lost(uint32_t frames);
    // Begins a claimed preview once the capture before it has ended, and ends a reservation
    // that was not claimed in time.
    Decision tick(int64_t now_us);

    // ---- Results of the capture ---------------------------------------------------------
    void started(bool ok);  // after Decision::Capture::start
    // The GSVmulti text stream started its own capture. It ends with finished().
    void gsvmulti_started();
    // The capture ended, every stream on it closed, it is released. `error` tells why it ended
    // without a stop, a text that stays valid.
    void finished(const char *error = nullptr);

    // ---- Queries ------------------------------------------------------------------------
    Stream stream() const
    {
        return stream_;
    }
    // A stream carries frames of the capture: a classic session or a streaming preview.
    bool live() const
    {
        return live_;
    }
    // The stream on the port owns the capture, so its end stops it.
    bool stream_owns() const;
    Snapshot snapshot() const;

private:
    using Id = std::array<char, id_bytes + 1>;
    bool capture_free() const;
    bool takeable() const;  // a running monitoring capture that is not stopping
    // A running capture a claimed preview can carry: the autonomous one, or the one it handed
    // to this reservation, in the profile of the preview.
    bool joinable() const;
    Decision begin_preview();
    Decision end_preview(bool abandon);
    Reply busy(Owner owner, const char *next = "wait") const;

    Owner owner_ = Owner::none;
    capture::Profile profile_ = capture::Profile::full;
    bool starting_ = false;  // a start was decided, started() not yet called
    bool boot_pending_ = true;
    bool running_ = false;
    bool stopping_ = false;
    uint32_t epoch_ = 0;
    Stream stream_ = Stream::none;
    bool live_ = false;
    Phase phase_ = Phase::none;
    bool claimed_ = false;  // a connection claimed the reserved preview
    Id id_{};
    Token token_{};
    capture::Profile preview_profile_ = capture::Profile::full;
    int64_t deadline_us_ = 0;
    int64_t progress_us_ = 0;
    uint32_t losses_ = 0;
    uint32_t stalled_ = 0;
    bool restarting_ = false;
    int64_t restart_at_us_ = -1;  // -1: the wait has not begun
    int64_t restart_wait_us_ = restart_min_us;
    int64_t autonomous_since_us_ = -1;  // first tick() of the running autonomous capture
    uint32_t errors_ = 0;
    const char *last_error_ = nullptr;
};

}  // namespace acquisition
