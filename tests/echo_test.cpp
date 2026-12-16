// Compile-time checks of the shell echo rules. Build with any C++20 compiler, for example
// clang++ -std=c++20 -fsyntax-only -Imain tests/echo_test.cpp
#include "echo.hpp"

#include <string_view>

// True if a terminal shows `screen` while `typed` is entered one character at a time.
static constexpr bool shows(std::string_view typed, std::string_view screen)
{
    if (typed.size() != screen.size()) {
        return false;
    }
    for (size_t i = 0; i < typed.size(); ++i) {
        const char echoed = shell::echo::masked(typed.substr(0, i), typed[i]) ? '*' : typed[i];
        if (echoed != screen[i]) {
            return false;
        }
    }
    return true;
}

static_assert(shows("status", "status"));
static_assert(shows("wifi status", "wifi status"));
static_assert(shows("wifi set", "wifi set"));
static_assert(shows("wifi set lab", "wifi set lab"));
static_assert(shows("wifi set lab ", "wifi set lab "));
static_assert(shows("wifi set lab abc", "wifi set lab ***"));
static_assert(shows("  wifi\tset  lab\t abc", "  wifi\tset  lab\t ***"));
static_assert(shows(R"(wifi set "x" abc)", R"(wifi set "x" ***)"));
static_assert(shows(R"(wifi set "two words" a b)", R"(wifi set "two words" ***)"));
static_assert(shows(R"(wifi set "a\"b c" pw)", R"(wifi set "a\"b c" **)"));
static_assert(shows(R"(wifi set "x"y)", R"(wifi set "x"*)"));
static_assert(shows(R"(wifi set "unclosed pw)", R"(wifi set "unclosed pw)"));
static_assert(shows("wifiset lab abc", "wifiset lab abc"));
static_assert(shows("wifi settings lab abc", "wifi settings lab abc"));

int main() {}
