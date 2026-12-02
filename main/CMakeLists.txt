idf_component_register(SRCS "main.cpp" "iis3dwb.cpp" "xyz_capture.cpp" "usb_data.cpp" "usb_shell.cpp" "gsvmulti_stream.cpp" "processing.cpp"
                       PRIV_REQUIRES log esp_driver_spi esp_driver_gpio esp_timer esp_rom heap)

# The resampler runs for every sensor sample. Optimise it even in debug builds.
set_source_files_properties(processing.cpp PROPERTIES COMPILE_OPTIONS "-O2")
