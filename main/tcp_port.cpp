#include "tcp_port.hpp"

#include <fcntl.h>
#include <algorithm>
#include <atomic>
#include <cerrno>

#include "esp_log.h"
#include "esp_timer.h"
#include "lwip/sockets.h"
#include "transport.hpp"
#include "xyz_capture.hpp"

namespace transport::tcp {
namespace {

constexpr char TAG[] = "tcp_data";
constexpr int64_t LISTEN_RETRY_US = 1'000'000;
// A frame may wait almost as long as the capture ring can hold the blocks behind it. The rest is
// left for the frames that go out before the oldest block of the ring.
constexpr int64_t SEND_DEADLINE_US = 4'000'000;
static_assert(SEND_DEADLINE_US + 500'000 < capture::ring_duration_us);
constexpr int64_t HALF_CLOSED_IDLE_US = 5'000'000;

// Bit 0 holds IPv4 readiness. The other bits let the data task see a brief outage
// even if the station already has an address again by the next poll.
std::atomic<uint32_t> link_state{0};

// Written by the data task, read by the shell.
std::atomic<uint32_t> clients{0};
std::atomic<uint32_t> send_timeouts{0};
std::atomic<uint32_t> longest_wait_ms{0};

bool try_again(int error)
{
    return error == EAGAIN || error == EWOULDBLOCK || error == EINTR;
}

bool transient_accept_error(int error)
{
    return try_again(error) || error == ECONNABORTED || error == ECONNRESET || error == ENOTCONN ||
           error == ENFILE || error == EMFILE || error == ENOBUFS || error == ENOMEM;
}

bool socket_option(int socket, int level, int name, int value)
{
    return setsockopt(socket, level, name, &value, sizeof(value)) == 0;
}

void close_socket(int &socket)
{
    if (socket >= 0) {
        close(socket);
        socket = -1;
    }
}

class TcpPort final : public Port {
public:
    bool connected() override
    {
        return client_ >= 0;
    }

    size_t write(const uint8_t *data, size_t size) override
    {
        if (!connected() || size == 0) {
            return 0;
        }
        const int64_t now = esp_timer_get_time();
        if (send_started_us_ < 0) {
            send_started_us_ = now;
        } else if (now - send_started_us_ >= SEND_DEADLINE_US) {
            ESP_LOGW(TAG, "frame send deadline exceeded");
            ++send_timeouts;
            close_client();
            return 0;
        }
        const int sent = send(client_, data, size, MSG_DONTWAIT);
        if (sent > 0) {
            last_write_us_ = now;
            if (static_cast<size_t>(sent) == size) {
                note_wait(now);
                send_started_us_ = -1;
            }
            return static_cast<size_t>(sent);
        }

        const int error = errno;
        if (sent < 0 && !try_again(error) && error != ENOBUFS && error != ENOMEM) {
            ESP_LOGW(TAG, "send failed, errno %d", error);
            close_client();
        }
        return 0;
    }

    // TCP is a read-only feed. The poll loop consumes and discards incoming bytes.
    size_t read(uint8_t *, size_t) override
    {
        return 0;
    }
    void clear_input() override {}
    void clear_output() override {}

    void poll(bool selected)
    {
        const uint32_t link = link_state.load();
        if (link != last_link_ || !selected || (link & 1u) == 0) {
            last_link_ = link;
            reset();
            listen_at_us_ = 0;
            return;
        }
        // Keep a disconnected state visible to the data task for one iteration before
        // accepting a new socket, so the new client can only start with a fresh INFO.
        if (closed_client_) {
            closed_client_ = false;
            return;
        }
        // A FIN can also come from a client that closed its whole socket. Allow
        // half-closes while data flows but free an idle socket for the next client.
        if (connected() && input_closed_ &&
            esp_timer_get_time() - last_write_us_ >= HALF_CLOSED_IDLE_US) {
            close_client();
            return;
        }
        if (listener_ < 0 && esp_timer_get_time() >= listen_at_us_) {
            open_listener();
        }
        if (listener_ < 0) {
            return;
        }

        fd_set readable;
        FD_ZERO(&readable);
        FD_SET(listener_, &readable);
        fd_set errors;
        FD_ZERO(&errors);
        if (connected()) {
            if (!input_closed_) {
                FD_SET(client_, &readable);
            }
            FD_SET(client_, &errors);
        }
        timeval timeout{};
        const int ready =
            select(std::max(listener_, client_) + 1, &readable, nullptr, &errors, &timeout);
        if (ready < 0 && !try_again(errno)) {
            ESP_LOGW(TAG, "select failed, errno %d", errno);
            reset();
            listen_at_us_ = esp_timer_get_time() + LISTEN_RETRY_US;
        } else if (ready > 0) {
            if (connected() &&
                (FD_ISSET(client_, &errors) || (FD_ISSET(client_, &readable) && !drain_input()))) {
                close_client();
            }
            if (!closed_client_ && FD_ISSET(listener_, &readable)) {
                accept_client();
            }
        }
    }

private:
    void note_wait(int64_t now)
    {
        const auto wait_ms = static_cast<uint32_t>((now - send_started_us_) / 1000);
        if (wait_ms > longest_wait_ms.load(std::memory_order_relaxed)) {
            longest_wait_ms.store(wait_ms, std::memory_order_relaxed);
        }
    }

    void open_listener()
    {
        listener_ = socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
        sockaddr_in local{};
        local.sin_family = AF_INET;
        local.sin_port = htons(port_number);
        local.sin_addr.s_addr = htonl(INADDR_ANY);
        if (listener_ < 0 || fcntl(listener_, F_SETFL, O_NONBLOCK) < 0 ||
            !socket_option(listener_, SOL_SOCKET, SO_REUSEADDR, 1) ||
            bind(listener_, reinterpret_cast<const sockaddr *>(&local), sizeof(local)) < 0 ||
            listen(listener_, 1) < 0) {
            ESP_LOGW(TAG, "open listener failed, errno %d", errno);
            close_socket(listener_);
            listen_at_us_ = esp_timer_get_time() + LISTEN_RETRY_US;
            return;
        }
        ESP_LOGI(TAG, "listening on port %u", static_cast<unsigned>(port_number));
    }

    void accept_client()
    {
        int incoming = accept(listener_, nullptr, nullptr);
        if (incoming < 0) {
            const int error = errno;
            if (!transient_accept_error(error)) {
                ESP_LOGW(TAG, "accept failed, errno %d", error);
                close_socket(listener_);
                listen_at_us_ = esp_timer_get_time() + LISTEN_RETRY_US;
            }
            return;
        }
        if (connected()) {
            close_socket(incoming);
            return;
        }
        if (fcntl(incoming, F_SETFL, O_NONBLOCK) < 0 ||
            !socket_option(incoming, IPPROTO_TCP, TCP_NODELAY, 1) ||
            !socket_option(incoming, SOL_SOCKET, SO_KEEPALIVE, 1) ||
            !socket_option(incoming, IPPROTO_TCP, TCP_KEEPIDLE, 10) ||
            !socket_option(incoming, IPPROTO_TCP, TCP_KEEPINTVL, 3) ||
            !socket_option(incoming, IPPROTO_TCP, TCP_KEEPCNT, 3)) {
            ESP_LOGW(TAG, "configure client failed, errno %d", errno);
            close_socket(incoming);
            return;
        }
        client_ = incoming;
        ++clients;
        longest_wait_ms.store(0, std::memory_order_relaxed);
        input_closed_ = false;
        send_started_us_ = -1;
        last_write_us_ = esp_timer_get_time();
        ESP_LOGI(TAG, "client connected");
    }

    bool drain_input()
    {
        uint8_t ignored[64];
        const int received = recv(client_, ignored, sizeof(ignored), MSG_DONTWAIT);
        if (received == 0) {
            // A receive-only client may close its send side while continuing to read.
            input_closed_ = true;
        }
        return received >= 0 || try_again(errno);
    }

    void close_client()
    {
        if (connected()) {
            if (send_started_us_ >= 0) {
                note_wait(esp_timer_get_time());
            }
            close_socket(client_);
            closed_client_ = true;
            ESP_LOGI(TAG, "client disconnected");
        }
    }

    void reset()
    {
        close_client();
        close_socket(listener_);
    }

    int listener_ = -1;
    int client_ = -1;
    uint32_t last_link_ = 0;
    int64_t listen_at_us_ = 0;
    int64_t send_started_us_ = -1;
    int64_t last_write_us_ = 0;
    bool closed_client_ = false;
    bool input_closed_ = false;
};

TcpPort server;

}  // namespace

Port &port()
{
    return server;
}

void poll(bool selected)
{
    server.poll(selected);
}

Statistics statistics()
{
    return {clients.load(), send_timeouts.load(), longest_wait_ms.load()};
}

void link_changed(bool ready)
{
    // One writer, the station event task.
    link_state.store(((link_state.load() + 2u) & ~1u) | static_cast<uint32_t>(ready));
}

}  // namespace transport::tcp
