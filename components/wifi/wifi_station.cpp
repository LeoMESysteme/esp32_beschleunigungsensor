#include "wifi_station.hpp"

#include <algorithm>
#include <atomic>
#include <cstdint>
#include <cstdio>
#include <cstring>

#include "esp_check.h"
#include "esp_event.h"
#include "esp_mac.h"
#include "esp_netif.h"
#include "esp_timer.h"
#include "esp_wifi.h"
#include "esp_wifi_default.h"
#include "mdns.h"
#include "nvs.h"
#include "nvs_flash.h"

namespace wifi_station {
namespace {

constexpr char TAG[] = "wifi_station";
constexpr char NVS_NAMESPACE[] = "station";
constexpr char CREDENTIALS_KEY[] = "credentials";
constexpr int64_t FIRST_RETRY_US = 1'000'000;
constexpr int64_t MAX_RETRY_US = 30'000'000;

ESP_EVENT_DEFINE_BASE(STATION_CONTROL);
enum ControlEvent : int32_t { apply_credentials, retry };

struct Credentials {
    char ssid[33]{};
    char password[65]{};
};

LinkCallback link_callback = nullptr;
esp_netif_t *netif = nullptr;
esp_timer_handle_t retry_timer = nullptr;
std::array<char, 19> hostname{};
std::atomic<State> state{State::disabled};
std::atomic<uint32_t> address{0};
std::atomic<uint32_t> links_lost{0};
std::atomic<uint32_t> failed_tries{0};
std::atomic<uint32_t> beacon_timeouts{0};
std::atomic<uint32_t> loss_reason{0};
std::atomic<uint32_t> try_reason{0};

// After setup, the system event task owns the station and reconnect state.
bool started = false;
bool stopping = false;
int64_t retry_at_us = 0;
int64_t retry_delay_us = FIRST_RETRY_US;

bool valid(std::string_view ssid, std::string_view password)
{
    const auto printable = [](unsigned char ch) { return ch >= 0x20 && ch <= 0x7e; };
    const auto hex = [](char ch) {
        return (ch >= '0' && ch <= '9') || (ch >= 'a' && ch <= 'f') || (ch >= 'A' && ch <= 'F');
    };
    return !ssid.empty() && ssid.size() <= 32 && ssid.find('\0') == std::string_view::npos &&
           ((password.size() >= 8 && password.size() <= 63 &&
             std::all_of(password.begin(), password.end(), printable)) ||
            (password.size() == 64 && std::all_of(password.begin(), password.end(), hex)));
}

esp_err_t load(Credentials &credentials)
{
    nvs_handle_t nvs;
    const esp_err_t opened = nvs_open(NVS_NAMESPACE, NVS_READONLY, &nvs);
    if (opened != ESP_OK) {
        return opened;
    }
    size_t size = sizeof(credentials);
    const esp_err_t error = nvs_get_blob(nvs, CREDENTIALS_KEY, &credentials, &size);
    nvs_close(nvs);
    if (error != ESP_OK) {
        return error;
    }
    if (size != sizeof(credentials) || credentials.ssid[32] != '\0' ||
        credentials.password[64] != '\0' || !valid(credentials.ssid, credentials.password)) {
        return ESP_ERR_INVALID_SIZE;
    }
    return ESP_OK;
}

void down(State next)
{
    if (address.exchange(0) != 0 && link_callback != nullptr) {
        link_callback(false);
    }
    state.store(next);
}

void got_ip(const ip_event_got_ip_t &event)
{
    wifi_ap_record_t ap{};
    if (!started || event.esp_netif != netif || esp_wifi_sta_get_ap_info(&ap) != ESP_OK) {
        return;
    }
    retry_at_us = 0;
    retry_delay_us = FIRST_RETRY_US;
    const uint32_t previous = address.exchange(event.ip_info.ip.addr);
    state.store(State::connected);
    if (event.ip_info.ip.addr != previous) {
        ESP_LOGI(TAG, "%s.local at " IPSTR ", RSSI %d dBm", hostname.data(),
                 IP2STR(&event.ip_info.ip), ap.rssi);
        if (link_callback != nullptr) {
            if (previous != 0) {
                link_callback(false);
            }
            link_callback(true);
        }
    }
}

void post_retry(void *)
{
    if (esp_event_post(STATION_CONTROL, retry, nullptr, 0, 0) != ESP_OK) {
        ESP_ERROR_CHECK_WITHOUT_ABORT(esp_timer_start_once(retry_timer, 100'000));
    }
}

void schedule_retry()
{
    esp_timer_stop(retry_timer);
    retry_at_us = esp_timer_get_time() + retry_delay_us;
    const esp_err_t error = esp_timer_start_once(retry_timer, retry_delay_us);
    if (error != ESP_OK) {
        retry_at_us = 0;
        down(State::error);
        ESP_LOGE(TAG, "reconnect timer: %s", esp_err_to_name(error));
        return;
    }
    retry_delay_us = std::min(retry_delay_us * 2, MAX_RETRY_US);
}

void connect()
{
    retry_at_us = 0;
    const esp_err_t error = esp_wifi_connect();
    if (error != ESP_OK) {
        ESP_LOGW(TAG, "connect: %s", esp_err_to_name(error));
        schedule_retry();
    }
}

esp_err_t apply()
{
    if (stopping) {
        return ESP_OK;
    }
    retry_at_us = 0;
    retry_delay_us = FIRST_RETRY_US;
    esp_timer_stop(retry_timer);
    down(State::disabled);
    if (started) {
        ESP_RETURN_ON_ERROR(esp_wifi_stop(), TAG, "stop station");
        started = false;
        // The driver can queue a disconnect before STA_STOP. Wait for that stop
        // before starting the new configuration so the old event cannot trigger a retry.
        stopping = true;
        return ESP_OK;
    }

    Credentials credentials{};
    const esp_err_t error = load(credentials);
    if (error == ESP_ERR_NVS_NOT_FOUND) {
        return ESP_OK;
    }
    ESP_RETURN_ON_ERROR(error, TAG, "load credentials");

    wifi_config_t config{};
    std::memcpy(config.sta.ssid, credentials.ssid, sizeof(config.sta.ssid));
    std::memcpy(config.sta.password, credentials.password, sizeof(config.sta.password));
    config.sta.scan_method = WIFI_ALL_CHANNEL_SCAN;
    config.sta.sort_method = WIFI_CONNECT_AP_BY_SIGNAL;
    config.sta.threshold.authmode = WIFI_AUTH_WPA2_PSK;
    ESP_RETURN_ON_ERROR(esp_wifi_set_config(WIFI_IF_STA, &config), TAG, "configure station");
    ESP_RETURN_ON_ERROR(esp_wifi_start(), TAG, "start station");
    started = true;
    state.store(State::connecting);
    return ESP_OK;
}

void on_event(void *, esp_event_base_t base, int32_t id, void *data)
{
    const bool stopped = base == WIFI_EVENT && id == WIFI_EVENT_STA_STOP && stopping;
    if ((base == STATION_CONTROL && id == apply_credentials) || stopped) {
        if (stopped) {
            stopping = false;
        }
        if (apply() != ESP_OK) {
            down(State::error);
        }
        return;
    }
    if (base == STATION_CONTROL) {
        if (started && retry_at_us != 0 && esp_timer_get_time() >= retry_at_us) {
            connect();
        }
    } else if (started && base == WIFI_EVENT) {
        if (id == WIFI_EVENT_STA_START) {
            connect();
        } else if (id == WIFI_EVENT_STA_DISCONNECTED) {
            const auto &event = *static_cast<const wifi_event_sta_disconnected_t *>(data);
            ESP_LOGW(TAG, "disconnected, reason %u", static_cast<unsigned>(event.reason));
            const bool lost = address.load() != 0;
            ++(lost ? links_lost : failed_tries);
            (lost ? loss_reason : try_reason).store(event.reason);
            down(State::connecting);
            schedule_retry();
        } else if (id == WIFI_EVENT_STA_BEACON_TIMEOUT) {
            ESP_LOGW(TAG, "beacon timeout");
            ++beacon_timeouts;
        }
    } else if (started && base == IP_EVENT) {
        if (id == IP_EVENT_STA_GOT_IP) {
            got_ip(*static_cast<const ip_event_got_ip_t *>(data));
        } else if (id == IP_EVENT_STA_LOST_IP) {
            down(State::connecting);
        }
    }
}

esp_err_t prepare()
{
    if (netif != nullptr) {
        return ESP_OK;
    }
    ESP_RETURN_ON_ERROR(esp_netif_init(), TAG, "initialise network");
    esp_err_t error = esp_event_loop_create_default();
    if (error != ESP_ERR_INVALID_STATE) {
        ESP_RETURN_ON_ERROR(error, TAG, "create event loop");
    }
    uint8_t mac[6]{};
    ESP_RETURN_ON_ERROR(esp_read_mac(mac, ESP_MAC_WIFI_STA), TAG, "read station MAC");
    std::snprintf(hostname.data(), hostname.size(), "iis3dwb-%02x%02x%02x", mac[3], mac[4], mac[5]);

    wifi_init_config_t driver = WIFI_INIT_CONFIG_DEFAULT();
    driver.nvs_enable = 0;
    ESP_RETURN_ON_ERROR(esp_wifi_init(&driver), TAG, "initialise Wi-Fi");
    esp_err_t ret;
    esp_netif_config_t interface_config = ESP_NETIF_DEFAULT_WIFI_STA();
    esp_timer_create_args_t timer_config{};
    timer_config.callback = post_retry;
    timer_config.name = "wifi_retry";

    netif = esp_netif_new(&interface_config);
    ESP_GOTO_ON_FALSE(netif != nullptr, ESP_ERR_NO_MEM, fail, TAG, "allocate station interface");
    ESP_GOTO_ON_ERROR(esp_netif_attach_wifi_station(netif), fail, TAG, "attach station");
    ESP_GOTO_ON_ERROR(esp_wifi_set_default_wifi_sta_handlers(), fail, TAG, "attach station events");
    ESP_GOTO_ON_ERROR(esp_netif_set_hostname(netif, hostname.data()), fail, TAG, "set hostname");
    ESP_GOTO_ON_ERROR(esp_wifi_set_storage(WIFI_STORAGE_RAM), fail, TAG, "set driver storage");
    ESP_GOTO_ON_ERROR(esp_wifi_set_mode(WIFI_MODE_STA), fail, TAG, "set station mode");
    ESP_GOTO_ON_ERROR(esp_wifi_set_ps(WIFI_PS_NONE), fail, TAG, "disable modem sleep");
    ESP_GOTO_ON_ERROR(esp_timer_create(&timer_config, &retry_timer), fail, TAG,
                      "create retry timer");
    ESP_GOTO_ON_ERROR(esp_event_handler_register(WIFI_EVENT, ESP_EVENT_ANY_ID, on_event, nullptr),
                      fail, TAG, "register Wi-Fi events");
    ESP_GOTO_ON_ERROR(esp_event_handler_register(IP_EVENT, ESP_EVENT_ANY_ID, on_event, nullptr),
                      fail, TAG, "register IP events");
    ESP_GOTO_ON_ERROR(
        esp_event_handler_register(STATION_CONTROL, ESP_EVENT_ANY_ID, on_event, nullptr), fail, TAG,
        "register station controls");
    ESP_GOTO_ON_ERROR(mdns_init(), fail, TAG, "initialise mDNS");
    ret = mdns_hostname_set(hostname.data());
    if (ret == ESP_OK) {
        return ESP_OK;
    }
    mdns_free();

fail:
    esp_event_handler_unregister(STATION_CONTROL, ESP_EVENT_ANY_ID, on_event);
    esp_event_handler_unregister(IP_EVENT, ESP_EVENT_ANY_ID, on_event);
    esp_event_handler_unregister(WIFI_EVENT, ESP_EVENT_ANY_ID, on_event);
    if (retry_timer != nullptr) {
        esp_timer_delete(retry_timer);
        retry_timer = nullptr;
    }
    if (netif != nullptr) {
        esp_netif_destroy_default_wifi(netif);
        netif = nullptr;
    }
    esp_wifi_deinit();
    return ret;
}

esp_err_t request_apply()
{
    // Called only during startup or by the USB shell, outside the system event task.
    return esp_event_post(STATION_CONTROL, apply_credentials, nullptr, 0, portMAX_DELAY);
}

}  // namespace

esp_err_t init(LinkCallback callback)
{
    link_callback = callback;
    const esp_err_t initialised = nvs_flash_init();
    if (initialised != ESP_OK) {
        down(State::error);
        return initialised;
    }
    Credentials credentials{};
    const esp_err_t error = load(credentials);
    if (error == ESP_ERR_NVS_NOT_FOUND) {
        return ESP_OK;
    }
    esp_err_t result = error == ESP_OK ? prepare() : error;
    if (result == ESP_OK) {
        result = request_apply();
    }
    if (result != ESP_OK) {
        down(State::error);
    }
    return result;
}

esp_err_t set_credentials(std::string_view ssid, std::string_view password)
{
    if (!valid(ssid, password)) {
        return ESP_ERR_INVALID_ARG;
    }
    ESP_RETURN_ON_ERROR(prepare(), TAG, "prepare station");
    Credentials credentials{};
    ssid.copy(credentials.ssid, ssid.size());
    password.copy(credentials.password, password.size());
    nvs_handle_t nvs;
    ESP_RETURN_ON_ERROR(nvs_open(NVS_NAMESPACE, NVS_READWRITE, &nvs), TAG, "open settings");
    esp_err_t error = nvs_set_blob(nvs, CREDENTIALS_KEY, &credentials, sizeof(credentials));
    if (error == ESP_OK) {
        error = nvs_commit(nvs);
    }
    nvs_close(nvs);
    ESP_RETURN_ON_ERROR(error, TAG, "save credentials");
    return request_apply();
}

esp_err_t forget()
{
    nvs_handle_t nvs;
    const esp_err_t opened = nvs_open(NVS_NAMESPACE, NVS_READWRITE, &nvs);
    ESP_RETURN_ON_ERROR(opened, TAG, "open settings");
    esp_err_t error = nvs_erase_key(nvs, CREDENTIALS_KEY);
    if (error == ESP_OK) {
        error = nvs_commit(nvs);
    } else if (error == ESP_ERR_NVS_NOT_FOUND) {
        error = ESP_OK;
    }
    nvs_close(nvs);
    ESP_RETURN_ON_ERROR(error, TAG, "forget credentials");
    if (netif == nullptr) {
        down(State::disabled);
        return ESP_OK;
    }
    return request_apply();
}

Status status()
{
    Status result{};
    result.state = state.load();
    result.hostname = hostname;
    result.links_lost = links_lost.load();
    result.failed_tries = failed_tries.load();
    result.beacon_timeouts = beacon_timeouts.load();
    result.loss_reason = loss_reason.load();
    result.try_reason = try_reason.load();
    const esp_ip4_addr_t ip{address.load()};
    if (ip.addr != 0) {
        result.state = State::connected;
        wifi_ap_record_t ap{};
        if (esp_wifi_sta_get_ap_info(&ap) == ESP_OK) {
            result.rssi_dbm = ap.rssi;
        }
        esp_ip4addr_ntoa(&ip, result.ipv4.data(), result.ipv4.size());
    } else if (result.state == State::connected) {
        result.state = State::connecting;
    }
    return result;
}

}  // namespace wifi_station
