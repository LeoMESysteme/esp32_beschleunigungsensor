#pragma once

#include <array>
#include <cstddef>
#include <string_view>

namespace shell {

class WifiArguments {
public:
    bool parse(std::string_view input)
    {
        return take(input, ssid_, ssid_size_) && !input.empty() && separator(input.front()) &&
               take(input, password_, password_size_) &&
               input.find_first_not_of(" \t") == std::string_view::npos;
    }

    std::string_view ssid() const
    {
        return {ssid_.data(), ssid_size_};
    }
    std::string_view password() const
    {
        return {password_.data(), password_size_};
    }

private:
    static bool separator(char ch)
    {
        return ch == ' ' || ch == '\t';
    }

    static bool take(std::string_view &input, auto &buffer, size_t &size)
    {
        const size_t start = input.find_first_not_of(" \t");
        if (start == std::string_view::npos) {
            return false;
        }
        input.remove_prefix(start);
        const bool quoted = input.front() == '"';
        input.remove_prefix(quoted ? 1 : 0);
        size = 0;
        while (!input.empty()) {
            char ch = input.front();
            if (!quoted && separator(ch)) {
                break;
            }
            input.remove_prefix(1);
            if (quoted && ch == '"') {
                return size != 0;
            }
            if (quoted && ch == '\\') {
                if (input.empty() || (input.front() != '\\' && input.front() != '"')) {
                    return false;
                }
                ch = input.front();
                input.remove_prefix(1);
            }
            if (size == buffer.size()) {
                return false;
            }
            buffer[size++] = ch;
        }
        return !quoted && size != 0;
    }

    std::array<char, 32> ssid_{};
    std::array<char, 64> password_{};
    size_t ssid_size_ = 0;
    size_t password_size_ = 0;
};

}  // namespace shell
