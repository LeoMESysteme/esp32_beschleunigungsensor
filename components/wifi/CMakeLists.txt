idf_component_register(SRCS "wifi_station.cpp"
                       INCLUDE_DIRS "include"
                       PRIV_REQUIRES esp_event esp_hw_support esp_netif esp_timer esp_wifi
                                     log nvs_flash)
