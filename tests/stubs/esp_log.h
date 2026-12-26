#pragma once

// Stand-in for the ESP-IDF header in the host tests: checks the arguments, prints nothing.
template <typename... Arguments>
void host_log(const char *, const char *, const Arguments &...)
{}
#define ESP_LOGE(tag, ...) host_log(tag, __VA_ARGS__)
#define ESP_LOGW(tag, ...) host_log(tag, __VA_ARGS__)
#define ESP_LOGI(tag, ...) host_log(tag, __VA_ARGS__)
