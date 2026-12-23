idf_component_register(SRCS "main.cpp" "iis3dwb.cpp" "xyz_capture.cpp" "processing.cpp" "spectrum.cpp" "band_values.cpp" "envelope.cpp"
                            "monitor.cpp" "monitor_learned_set.cpp" "impact_rule.cpp" "health_trend.cpp" "impact_rhythm.cpp" "usb_cdc.cpp" "frame_builder.cpp" "data_stream.cpp"
                            "gsvmulti_stream.cpp" "shell_commands.cpp" "shell.cpp" "node_store.cpp"
                            "presets.cpp" "tcp_port.cpp" "welch.cpp" "cycle.cpp" "cycle_record.cpp" "cycle_bearing.cpp"
                            "bearing.cpp" "bearing_rules.cpp" "bearing_reference.cpp" "signal_check.cpp"
                            "pulse_track.cpp" "shadow_settings.cpp" "shadow_cycle.cpp"
                            "device_identity.cpp" "setup_service.cpp"
                            "setup_validation.cpp" "setup_changes.cpp" "setting_commands.cpp"
                            "settings_slots.cpp" "stored_settings.cpp" "acquisition.cpp" "raw_stream.cpp"
                            "recording_store.cpp" "interval_mode.cpp"
                       PRIV_REQUIRES log esp_driver_spi esp_driver_gpio esp_driver_mcpwm esp_driver_ledc esp_timer esp_rom heap nvs_flash esp_partition
                                    esp_app_format esp_hw_support
                                    espressif__esp-dsp lwip wifi)

# The resampler and the spectrum run for every sensor sample, the bearing core over a whole
# cycle window. Optimise them even in debug builds.
set_source_files_properties(processing.cpp spectrum.cpp band_values.cpp envelope.cpp monitor.cpp impact_rhythm.cpp
                            bearing.cpp bearing_rules.cpp signal_check.cpp welch.cpp cycle.cpp
                            PROPERTIES COMPILE_OPTIONS "-O2")

# Match the replay's interpolation and float32 operations.
set_source_files_properties(monitor_learned_set.cpp impact_rule.cpp health_trend.cpp PROPERTIES COMPILE_OPTIONS "-O2;-ffp-contract=off")
