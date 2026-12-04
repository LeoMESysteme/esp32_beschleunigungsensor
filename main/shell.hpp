#pragma once

// The monitoring shell. It runs on any transport::Port.
namespace shell {

// Task entry. `port` is the transport::Port that carries the shell.
void run(void *port);

}  // namespace shell
