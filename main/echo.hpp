#pragma once

#include <algorithm>
#include <string_view>

// Rules for the shell's echo of typed characters, without any I/O. They are constexpr, so
// tests/echo_test.cpp checks them at compile time.
namespace shell::echo {

constexpr bool separator(char ch)
{
    return ch == ' ' || ch == '\t';
}

// Removes `word` and the separators after it from the front of `line`. False if the line does
// not start with the word followed by at least one separator.
constexpr bool take_word(std::string_view &line, std::string_view word)
{
    if (!line.starts_with(word) || line.size() == word.size() || !separator(line[word.size()])) {
        return false;
    }
    line.remove_prefix(word.size());
    line.remove_prefix(std::min(line.find_first_not_of(" \t"), line.size()));
    return true;
}

// Removes a complete SSID argument, quoted or plain, from the front of `line`. False while the
// SSID is still being typed.
constexpr bool take_ssid(std::string_view &line)
{
    if (line.empty()) {
        return false;
    }
    if (line.front() != '"') {
        const size_t end = line.find_first_of(" \t");
        if (end == std::string_view::npos) {
            return false;
        }
        line.remove_prefix(end);
        return true;
    }
    for (size_t i = 1; i < line.size(); ++i) {
        if (line[i] == '\\') {
            ++i;
        } else if (line[i] == '"') {
            line.remove_prefix(i + 1);
            return true;
        }
    }
    return false;
}

// True if `ch`, typed after `before`, belongs to the password of `wifi set <ssid> <password>`
// and must be echoed as '*'. Separators between the SSID and the password stay visible.
constexpr bool masked(std::string_view before, char ch)
{
    before.remove_prefix(std::min(before.find_first_not_of(" \t"), before.size()));
    if (!take_word(before, "wifi") || !take_word(before, "set") || !take_ssid(before)) {
        return false;
    }
    const bool password_started = before.find_first_not_of(" \t") != std::string_view::npos;
    return password_started || !separator(ch);
}

}  // namespace shell::echo
