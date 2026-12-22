#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <mutex>

// A bounded queue of requests to one serving task, with one reply per request. A caller submits
// a request, gets a ticket and collects the reply of exactly this ticket, so replies never mix
// when several tasks ask at once. The serving task takes requests in the order they came. The
// lock is held only to copy a request or a reply, so the serving task never waits for a caller.
template <typename Request, typename Reply, size_t Size>
class CommandQueue {
public:
    // False when every slot holds a request or an uncollected reply.
    bool submit(const Request &request, uint32_t &ticket)
    {
        const std::lock_guard guard(lock_);
        for (Slot &slot : slots_) {
            if (slot.state == State::free) {
                slot.state = State::queued;
                slot.ticket = ticket = next_ticket_++;
                slot.request = request;
                return true;
            }
        }
        return false;
    }

    // For the serving task: the oldest request that is not taken yet.
    bool next(uint32_t &ticket, Request &request)
    {
        const std::lock_guard guard(lock_);
        Slot *oldest = nullptr;
        for (Slot &slot : slots_) {
            // Tickets wrap around: compare by distance.
            if (slot.state == State::queued &&
                (oldest == nullptr || static_cast<int32_t>(slot.ticket - oldest->ticket) < 0)) {
                oldest = &slot;
            }
        }
        if (oldest == nullptr) {
            return false;
        }
        oldest->state = State::taken;
        ticket = oldest->ticket;
        request = oldest->request;
        return true;
    }

    void answer(uint32_t ticket, const Reply &reply)
    {
        const std::lock_guard guard(lock_);
        for (Slot &slot : slots_) {
            if (slot.state == State::taken && slot.ticket == ticket) {
                slot.reply = reply;
                slot.state = State::answered;
                return;
            }
        }
    }

    // For the caller: true once the reply of its ticket is there. Frees the slot.
    bool collect(uint32_t ticket, Reply &reply)
    {
        const std::lock_guard guard(lock_);
        for (Slot &slot : slots_) {
            if (slot.state == State::answered && slot.ticket == ticket) {
                reply = slot.reply;
                slot.state = State::free;
                return true;
            }
        }
        return false;
    }

    size_t used() const
    {
        const std::lock_guard guard(lock_);
        size_t count = 0;
        for (const Slot &slot : slots_) {
            count += slot.state != State::free ? 1 : 0;
        }
        return count;
    }

private:
    enum class State : uint8_t { free, queued, taken, answered };
    struct Slot {
        State state = State::free;
        uint32_t ticket = 0;
        Request request{};
        Reply reply{};
    };

    mutable std::mutex lock_;
    std::array<Slot, Size> slots_{};
    uint32_t next_ticket_ = 1;
};
