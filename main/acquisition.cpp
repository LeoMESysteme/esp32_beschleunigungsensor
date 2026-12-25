#include "acquisition.hpp"

#include <algorithm>
#include <string_view>

namespace acquisition {

const char *name(Owner owner)
{
    switch (owner) {
        case Owner::classic:
            return "classic";
        case Owner::autonomous:
            return "autonomous";
        case Owner::preview:
            return "preview";
        case Owner::gsvmulti:
            return "gsvmulti";
        case Owner::none:
            break;
    }
    return nullptr;
}

const char *name(Phase phase)
{
    switch (phase) {
        case Phase::reserved:
            return "reserved";
        case Phase::streaming:
            return "streaming";
        case Phase::none:
            break;
    }
    return nullptr;
}

const char *name(capture::Profile profile)
{
    return profile == capture::Profile::monitoring ? "monitoring" : "full";
}

const char *name(Result result)
{
    switch (result) {
        case Result::busy:
            return "busy";
        case Result::unavailable:
            return "unavailable";
        case Result::not_owner:
            return "notOwner";
        case Result::ok:
            break;
    }
    return nullptr;
}

namespace {

Reply unavailable(const char *reason)
{
    Reply reply;
    reply.result = Result::unavailable;
    reply.reason = reason;
    return reply;
}

}  // namespace

bool Arbiter::capture_free() const
{
    return owner_ == Owner::none && !starting_ && !running_;
}

bool Arbiter::takeable() const
{
    return running_ && !stopping_ && profile_ == capture::Profile::monitoring;
}

bool Arbiter::joinable() const
{
    return running_ && !stopping_ && profile_ == preview_profile_ &&
           (owner_ == Owner::autonomous || owner_ == Owner::preview);
}

bool Arbiter::stream_owns() const
{
    return (stream_ == Stream::classic && owner_ == Owner::classic) ||
           (stream_ == Stream::setup && owner_ == Owner::preview);
}

Reply Arbiter::busy(Owner owner, const char *next) const
{
    Reply reply;
    reply.result = Result::busy;
    reply.owner = owner;
    reply.next = next;
    return reply;
}

Decision Arbiter::begin_preview()
{
    phase_ = Phase::streaming;
    live_ = true;
    if (!capture_free()) {
        // The autonomous capture, or one it handed to this reservation: see joinable().
        return {Decision::Capture::none, profile_, Decision::Stream::join};
    }
    owner_ = Owner::preview;
    profile_ = preview_profile_;
    starting_ = true;
    return {Decision::Capture::start, profile_, Decision::Stream::own};
}

Decision Arbiter::end_preview(bool abandon)
{
    const bool streaming = phase_ == Phase::streaming;
    phase_ = Phase::none;
    claimed_ = false;
    id_ = {};
    token_ = {};
    Decision decision;
    if (owner_ == Owner::preview) {
        // Started for the preview alone: it ends with the preview. Its stream sends the final
        // STATUS, unless it is abandoned.
        if ((running_ || starting_) && !stopping_) {
            stopping_ = true;
            decision.capture = Decision::Capture::stop;
        }
        if (abandon && streaming) {
            decision.stream = Decision::Stream::abandon;
            live_ = false;
        }
    } else if (streaming) {
        decision.stream = abandon ? Decision::Stream::abandon : Decision::Stream::end;
        live_ = false;
    }
    return decision;
}

Reply Arbiter::preview_start(std::string_view id, std::optional<capture::Profile> wish,
                             const Conditions &now, int64_t now_us, std::string_view token,
                             Decision &decision)
{
    decision = {};
    if (phase_ != Phase::none) {
        if (id == std::string_view(id_.data())) {
            Reply again;  // the same request again
            again.token = token_;
            return again;
        }
        return busy(Owner::preview);
    }
    if (!now.ready) {
        return unavailable("restoring");
    }
    if (now.sensor != nullptr) {
        return unavailable(now.sensor);
    }
    if (now.gsvmulti) {
        return unavailable("gsvmulti");
    }
    if (now.tcp) {
        return unavailable("tcpOutput");
    }
    if (stream_ == Stream::classic) {
        return busy(Owner::classic);  // a program holds the data port
    }
    if (owner_ == Owner::autonomous && !stopping_) {
        if (wish && *wish != profile_) {
            Reply reply = busy(Owner::autonomous, "preview.start");
            reply.profile = profile_;
            return reply;
        }
        preview_profile_ = profile_;
    } else if (capture_free()) {
        preview_profile_ = wish.value_or(now.mode_profile);
    } else {
        return busy(owner_ == Owner::none ? Owner::preview : owner_);
    }
    id_ = {};
    id.copy(id_.data(), std::min(id.size(), id_bytes));
    token_ = {};
    token.copy(token_.data(), std::min(token.size(), token_bytes));
    phase_ = Phase::reserved;
    claimed_ = false;
    deadline_us_ = now_us + reservation_us;
    progress_us_ = now_us;
    Reply reply;
    reply.token = token_;
    return reply;
}

Reply Arbiter::preview_stop(std::string_view id, Decision &decision)
{
    decision = {};
    if (phase_ == Phase::none) {
        return {};
    }
    if (id != std::string_view(id_.data())) {
        Reply reply = busy(Owner::preview);
        reply.result = Result::not_owner;
        return reply;
    }
    decision = end_preview(false);
    return {};
}

Decision Arbiter::after_restore(const Conditions &now, bool enabled, Reply *reply)
{
    Decision decision;
    if (!boot_pending_ || !now.ready) {
        return decision;
    }
    // A sensor that is still being set up may come up on a later pass: decide then, so a slow
    // start after a brown-out does not cost the whole boot its autonomous capture.
    if (enabled && now.sensor != nullptr && std::string_view(now.sensor) == "sensorInitialising") {
        return decision;
    }
    boot_pending_ = false;
    if (enabled) {
        const Reply result = autonomous_start(now, decision);
        if (reply != nullptr) {
            *reply = result;
        }
    }
    return decision;
}

Reply Arbiter::autonomous_start(const Conditions &now, Decision &decision)
{
    decision = {};
    if (owner_ == Owner::autonomous && !stopping_) {
        return {};
    }
    if (!now.ready) {
        return unavailable("restoring");
    }
    if (now.sensor != nullptr) {
        return unavailable(now.sensor);
    }
    if (now.gsvmulti) {
        return unavailable("gsvmulti");
    }
    if (capture_free()) {
        if (phase_ == Phase::reserved && preview_profile_ != capture::Profile::monitoring) {
            return busy(Owner::preview);
        }
        owner_ = Owner::autonomous;
        profile_ = capture::Profile::monitoring;
        starting_ = true;
        restarting_ = false;
        decision = {Decision::Capture::start, profile_, Decision::Stream::none};
        return {};
    }
    if (takeable() && owner_ != Owner::autonomous) {
        owner_ = Owner::autonomous;  // the stream on the port goes on, joined
        restarting_ = false;
        return {};
    }
    return busy(owner_ == Owner::none ? Owner::preview : owner_);
}

Decision Arbiter::restart(const Conditions &now, int64_t now_us, bool &tried)
{
    tried = false;
    if (!restarting_) {
        return {};
    }
    if (restart_at_us_ < 0) {
        restart_at_us_ = now_us + restart_wait_us_;
        restart_wait_us_ = std::min(2 * restart_wait_us_, restart_max_us);
    }
    if (now_us < restart_at_us_) {
        return {};
    }
    if (!capture_free() || phase_ != Phase::none || now.gsvmulti) {
        restart_at_us_ = now_us + restart_min_us;  // no new error, so the wait does not grow
        return {};
    }
    tried = true;
    restart_at_us_ = -1;
    Decision decision;
    autonomous_start(now, decision);  // a refusal waits again
    return decision;
}

Reply Arbiter::autonomous_stop(Decision &decision)
{
    decision = {};
    restarting_ = false;
    if (owner_ != Owner::autonomous || stopping_) {
        return {};
    }
    if (stream_ == Stream::classic && live_) {
        owner_ = Owner::classic;
    } else if (stream_ == Stream::setup && live_) {
        owner_ = Owner::preview;
    } else if (phase_ == Phase::reserved) {
        owner_ = Owner::preview;  // ends with the reservation if the port does not open
    } else {
        stopping_ = true;
        decision.capture = Decision::Capture::stop;
    }
    return {};
}

Decision Arbiter::port_opened(int64_t)
{
    stream_ = Stream::classic;
    return {};
}

Decision Arbiter::claim(std::string_view token, int64_t now_us, bool &taken)
{
    taken = false;
    const bool connection = stream_ == Stream::setup || (stream_ == Stream::classic && !live_);
    if (phase_ != Phase::reserved || !connection || token.empty() ||
        token != std::string_view(token_.data())) {
        return {};
    }
    // A capture of another owner that is not stopping, or in another profile, stays as it is.
    if (!capture_free() && !joinable() && !stopping_) {
        return {};
    }
    taken = true;
    claimed_ = true;
    stream_ = Stream::setup;
    progress_us_ = now_us;
    if (capture_free() || joinable()) {
        return begin_preview();
    }
    return {};  // tick() begins it once the stopping capture is released
}

Decision Arbiter::port_closed()
{
    Decision decision;
    // A reservation that this connection did not claim waits for the one that does.
    if (stream_ == Stream::setup && (phase_ == Phase::streaming || claimed_)) {
        decision = end_preview(false);
    } else if (stream_ == Stream::classic && owner_ == Owner::classic && (running_ || starting_) &&
               !stopping_) {
        stopping_ = true;
        decision.capture = Decision::Capture::stop;
    }
    decision.stream = Decision::Stream::none;  // the data task drops what was left to send
    stream_ = Stream::none;
    live_ = false;
    return decision;
}

Decision Arbiter::classic_session(capture::Profile profile)
{
    if (stream_ != Stream::classic || live_) {
        return {};
    }
    if (capture_free()) {
        owner_ = Owner::classic;
        profile_ = profile;
        starting_ = true;
        live_ = true;
        return {Decision::Capture::start, profile, Decision::Stream::own};
    }
    if (owner_ == Owner::autonomous && running_ && !stopping_) {
        live_ = true;
        return {Decision::Capture::none, profile_, Decision::Stream::join};
    }
    return {};
}

Decision Arbiter::classic_stop()
{
    if (stream_ != Stream::classic || !live_) {
        return {};
    }
    if (owner_ == Owner::classic) {
        if ((running_ || starting_) && !stopping_) {
            stopping_ = true;
            return {Decision::Capture::stop, profile_, Decision::Stream::none};
        }
        return {};
    }
    live_ = false;
    return {Decision::Capture::none, profile_, Decision::Stream::end};
}

Decision Arbiter::preview_output(bool waiting, bool progress, int64_t now_us)
{
    if (stream_ != Stream::setup || phase_ != Phase::streaming) {
        return {};
    }
    if (progress || !waiting) {
        progress_us_ = now_us;
        return {};
    }
    if (now_us - progress_us_ < stall_us) {
        return {};
    }
    ++stalled_;
    return end_preview(true);
}

void Arbiter::lost(uint32_t frames)
{
    losses_ += frames;
}

Decision Arbiter::tick(int64_t now_us)
{
    if (owner_ == Owner::autonomous && running_ && !stopping_) {
        if (autonomous_since_us_ < 0) {
            autonomous_since_us_ = now_us;
        } else if (now_us - autonomous_since_us_ >= restart_max_us) {
            restart_wait_us_ = restart_min_us;
        }
    }
    if (phase_ == Phase::reserved && claimed_ && (capture_free() || joinable())) {
        progress_us_ = now_us;
        return begin_preview();
    }
    if (phase_ == Phase::reserved && now_us >= deadline_us_) {
        return end_preview(false);
    }
    return {};
}

void Arbiter::started(bool ok)
{
    starting_ = false;
    if (ok) {
        running_ = true;
        ++epoch_;
        return;
    }
    if (stream_owns()) {
        live_ = false;
    }
    if (owner_ == Owner::preview) {
        phase_ = Phase::none;
        claimed_ = false;
        id_ = {};
        token_ = {};
    }
    if (owner_ == Owner::autonomous && errors_ > 0) {
        restarting_ = true;  // the sensor is still not ready after an error: wait again
    }
    owner_ = Owner::none;
}

void Arbiter::gsvmulti_started()
{
    owner_ = Owner::gsvmulti;
    profile_ = capture::Profile::full;
    running_ = true;
    ++epoch_;
}

void Arbiter::finished(const char *error)
{
    const Owner ended = owner_;
    if (ended == Owner::autonomous && !stopping_) {
        restarting_ = true;
        restart_at_us_ = -1;
        ++errors_;
        last_error_ = error;
    }
    autonomous_since_us_ = -1;
    owner_ = Owner::none;
    running_ = stopping_ = starting_ = false;
    // Every stream on the capture got its final STATUS.
    live_ = false;
    if (phase_ == Phase::streaming || ended == Owner::preview) {
        phase_ = Phase::none;
        claimed_ = false;
        id_ = {};
        token_ = {};
    }
}

Snapshot Arbiter::snapshot() const
{
    Snapshot snapshot;
    snapshot.owner = owner_;
    snapshot.profile = profile_;
    snapshot.running = running_;
    snapshot.epoch = epoch_;
    snapshot.stream = stream_;
    snapshot.preview = phase_;
    snapshot.preview_profile = preview_profile_;
    snapshot.preview_shared = phase_ != Phase::none && owner_ != Owner::preview &&
                              !(phase_ == Phase::reserved && owner_ == Owner::none);
    snapshot.preview_losses = losses_;
    snapshot.previews_stalled = stalled_;
    snapshot.errors = errors_;
    snapshot.last_error = last_error_;
    snapshot.restarting = restarting_;
    return snapshot;
}

}  // namespace acquisition
