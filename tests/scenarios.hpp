// Runs every scenario of a host test in a process of its own. The code under test keeps its state
// in static variables, so only a new process is a restart of the node.
#pragma once

#include <cstdio>
#include <cstdlib>
#include <span>
#include <string>

namespace scenarios {

struct Scenario {
    const char *name;
    void (*run)();
};

// Runs this program again with `arguments`. True when it ends without an error.
inline bool run_again(const char *program, const std::string &arguments)
{
    std::string command = "\"" + std::string(program) + "\" " + arguments;
#ifdef _WIN32
    command = "\"" + command + "\"";  // cmd /c removes the outer pair of quotes
#endif
    std::fflush(stdout);
    return std::system(command.c_str()) == 0;
}

// Without an argument all scenarios, with the name of a scenario only that one.
inline int main(int argc, char **argv, std::span<const Scenario> list)
{
    int failed = 0;
    int found = 0;
    for (const Scenario &scenario : list) {
        if (argc > 1) {
            if (std::string(argv[1]) == scenario.name) {
                scenario.run();
                ++found;
            }
        } else if (!run_again(argv[0], scenario.name)) {
            std::printf("failed: %s\n", scenario.name);
            ++failed;
        } else {
            ++found;
        }
    }
    return failed == 0 && found > 0 ? 0 : 1;
}

}  // namespace scenarios
