#include "wifi_arguments.hpp"

#include <cassert>
#include <string>

int main()
{
    shell::WifiArguments credentials;
    constexpr auto quoted = R"("Machine Room" "two words\"and\\more")";
    assert(credentials.parse(quoted));
    assert(credentials.ssid() == "Machine Room");
    assert(credentials.password() == "two words\"and\\more");

    const std::string ssid(32, 's');
    const std::string password(64, 'a');
    assert(credentials.parse(ssid + "\t" + password));
    assert(credentials.ssid() == ssid && credentials.password() == password);
    assert(!credentials.parse(ssid + "s " + password));
    assert(!credentials.parse(ssid + " " + password + "a"));
    assert(!credentials.parse("lab"));
    assert(!credentials.parse(R"(lab "unclosed)"));
    assert(!credentials.parse(R"("lab"password)"));
    assert(!credentials.parse("lab password unexpected"));
}
