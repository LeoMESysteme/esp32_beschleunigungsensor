idf_component_register(SRCS "main.cpp" "iis3dwb.cpp" "xyz_capture.cpp" "usb_data.cpp" "usb_shell.cpp" "gsvmulti_stream.cpp"
                       PRIV_REQUIRES log esp_driver_spi esp_driver_gpio esp_timer esp_rom)
