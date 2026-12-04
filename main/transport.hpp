#pragma once

#include <cstddef>
#include <cstdint>

// A byte stream in both directions: a USB CDC interface today, a TCP connection later. The
// data stream and the shell use only this interface, so they do not depend on TinyUSB.
// Every port is served by one task. No call blocks.
namespace transport {

class Port {
public:
    // True while a program on the other side holds the port open.
    virtual bool connected() = 0;
    // Queues up to `size` bytes and starts sending them. Returns the number of bytes taken,
    // 0 when the transmit buffer is full.
    virtual size_t write(const uint8_t *data, size_t size) = 0;
    // Copies up to `capacity` received bytes. Returns 0 when nothing has arrived.
    virtual size_t read(uint8_t *data, size_t capacity) = 0;
    // Drops received bytes that have not been read.
    virtual void clear_input() = 0;
    // Drops queued bytes that have not been sent.
    virtual void clear_output() = 0;

protected:
    ~Port() = default;
};

}  // namespace transport
