idf_component_register(SRCS "main.cpp" "iis3dwb.cpp" "xyz_capture.cpp" "processing.cpp" "spectrum.cpp"
                            "monitor.cpp" "monitor_learned_set.cpp" "impact_rhythm.cpp" "usb_cdc.cpp" "frame_builder.cpp" "data_stream.cpp"
                            "gsvmulti_stream.cpp" "shell_commands.cpp" "shell.cpp" "node_store.cpp"
                            "presets.cpp" "tcp_port.cpp" "welch.cpp" "cycle.cpp" "cycle_record.cpp" "cycle_bearing.cpp"
                            "bearing.cpp" "bearing_rules.cpp" "signal_check.cpp"
                       PRIV_REQUIRES log esp_driver_spi esp_driver_gpio esp_timer esp_rom heap nvs_flash esp_partition
                                    espressif__esp-dsp lwip wifi)

# The resampler and the spectrum run for every sensor sample, the bearing core over a whole
# cycle window. Optimise them even in debug builds.
set_source_files_properties(processing.cpp spectrum.cpp monitor.cpp impact_rhythm.cpp
                            bearing.cpp bearing_rules.cpp signal_check.cpp
                            PROPERTIES COMPILE_OPTIONS "-O2")

# Reconstruct histogram values with the same float32 operations as the replay.
set_source_files_properties(monitor_learned_set.cpp PROPERTIES COMPILE_OPTIONS "-O2;-ffp-contract=off")
