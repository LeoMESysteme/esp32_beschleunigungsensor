
(function (root) {
  "use strict";
  // --- Supply
  const V_BAT = 3.7, ETA_ACTIVE = 0.90, ETA_SLEEP = 0.75;
  // --- ESP32-S3 chip at 3.3 V, datasheet v2.2, table 5-9
  const CPU_MA = { 80: 42.6, 160: 54.6, 240: 65.9 };
  const WAITI_MA = { 80: 36.1, 160: 42.3, 240: 47.6 };
  const MEM_MA = 5.0;
  // --- XIAO ESP32S3 board at the battery pad, 3.8 V
  const XIAO_DEEP_SLEEP_MA = 0.014, XIAO_LIGHT_SLEEP_MA = 2.0, XIAO_WIFI_MA = 100.0, XIAO_V = 3.8;
  const USER_LED_MA = (3.3 - 2.0) / 1.5;
  const WIFI_AUTO_LIGHT_SLEEP_MA = 2.45;
  // Sustained TCP upload over Wi-Fi (assumption: below the 193 KiB/s measured on the bench)
  const WIFI_BYTES_PER_S = 150e3;
  // --- IIS3DWB
  const IIS_ON_MA = 1.1, IIS_PD_MA = 0.005, IIS_START_S = 0.02;
  // --- Wio-SX1262
  const LORA_TX_MA = { 22: 125.0, 14: 45.0 + 2.0 };
  const LORA_RX_MA = 7.6, LORA_SLEEP_MA = 0.00162;
  // --- Carrier and battery hardware
  const CARRIER_SLEEP_MA = 0.005, BATTERY_HW_MA = 0.005;
  // --- Firmware timing and order analysis
  const DSP_S_PER_S = 0.1567, RECORD_BUSY_240 = 0.03;
  const CYCLE_WINDOW_S = 10.65, ORDER_AXIS_S = 0.91;
  const HOURS_PER_MONTH = 365.25 * 24 / 12;

  function orderComputeFactor(axes) {
    return 1 + axes * ORDER_AXIS_S / (CYCLE_WINDOW_S * DSP_S_PER_S);
  }

  // Scenario fields and defaults, with budget.py's names.
  const DEFAULTS = Object.freeze({
    interval_s: 600, measure_s: CYCLE_WINDOW_S, radio: "wifi",
    wifi_connect_s: 3.0, wifi_wait_s: 0.0, wifi_wait_ps: false, wifi_send_s: 0.2, send_every: 1,
    alarms_per_day: 0.0,
    lora_sf: 7, lora_payload: 50, lora_dbm: 22, lora_rx_s: 0.1, lora_wait_s: 2.0,
    wifi_raw_per_day: 1.0, wifi_suspicion_per_day: 0.1, wifi_config_per_day: 0.0,
    wifi_raw_bytes: 1600000,
    esp_sleeps_on_air: false, boot_s: 0.35, record_mhz: 240, record_light_sleep: false,
    record_awake: 0.15, compute_mhz: 240, compute_factor: orderComputeFactor(1),
    compute_speedup: 1.0, compute_bound: 0.7, save_s: 0.05, sleep: "deep", sensor_gated: false,
    led_in_sleep: false, encoder_w: 0.0, encoder_eff: 0.85, clips_per_day: 0.0, clip_bytes: 8000,
    self_discharge_pct_month: 2.0, self_discharge: "proportional", usable: 0.85,
  });

  function scenario(kw) {
    for (const k of Object.keys(kw || {})) {
      if (!(k in DEFAULTS)) throw new TypeError("Unknown scenario field " + k);
    }
    return Object.assign({}, DEFAULTS, kw);
  }

  const rail = (ma3v3, eta = ETA_ACTIVE) => ma3v3 * 3.3 / (V_BAT * eta);
  const board = (ma3v8) => ma3v8 * XIAO_V / V_BAT;

  function loraAirtimeS(payload, sf = 7, bwHz = 125e3, cr = 1, preamble = 8, header = true, crc = true) {
    const symbol = 2 ** sf / bwHz;
    const ldro = symbol >= 16.38e-3;
    const bits = 8 * payload + (crc ? 16 : 0) - 4 * sf + 8 + (header ? 20 : 0);
    const blocks = Math.ceil(Math.max(bits, 0) / (4 * (ldro ? sf - 2 : sf)));
    return (preamble + 4.25 + 8 + blocks * (cr + 4)) * symbol;
  }

  function computeS(s) {
    const scale = s.compute_bound * 240 / s.compute_mhz + 1 - s.compute_bound;
    return s.measure_s * DSP_S_PER_S * s.compute_factor / s.compute_speedup * scale;
  }

  const espWaiting = (s) => (s.esp_sleeps_on_air ? board(XIAO_LIGHT_SLEEP_MA) : rail(WAITI_MA[80] + MEM_MA));

  function clipMah(s) {
    // With the radio split clips go over Wi-Fi.
    if (s.radio === "wifi" || s.radio === "lora_wifi") return board(XIAO_WIFI_MA) * (s.wifi_connect_s + s.clip_bytes / WIFI_BYTES_PER_S) / 3600;
    if (s.radio === "lora") {
      const packets = Math.ceil(s.clip_bytes / 214);
      const onAir = packets * loraAirtimeS(222, s.lora_sf);
      const busy = rail(LORA_TX_MA[s.lora_dbm]) + espWaiting(s);
      return (onAir * busy + packets * 0.05 * espWaiting(s)) / 3600;
    }
    return 0.0;
  }

  // Inputs budget.py rejects (ValueError, or KeyError for a clock without a table row).
  function check(s) {
    if (!["wifi", "lora", "lora_wifi", "none"].includes(s.radio) || !["deep", "light"].includes(s.sleep)
        || !Object.prototype.hasOwnProperty.call(LORA_TX_MA, s.lora_dbm)
        || Math.min(s.measure_s, s.boot_s, s.encoder_w) < 0
        || Math.min(s.alarms_per_day, s.wifi_raw_per_day, s.wifi_suspicion_per_day,
          s.wifi_config_per_day, s.wifi_raw_bytes) < 0
        || s.send_every < 1 || !(0 < s.record_awake && s.record_awake <= 1)) {
      throw new Error("Check scenario");
    }
    if (!(s.record_mhz in CPU_MA) || !(s.compute_mhz in CPU_MA)) throw new Error("Check scenario");
    for (const [k, v] of Object.entries(s)) {
      if (typeof v === "number" && !Number.isFinite(v)) throw new Error("Check scenario: " + k);
    }
  }

  // Returns [[phase, seconds, battery mA], ...] in budget.py's order. The phases fill one interval.
  function cycle(s = DEFAULTS) {
    check(s);
    const encoder = s.encoder_w * 1e3 / (V_BAT * s.encoder_eff);
    const f = s.record_mhz;
    let record;
    if (s.record_light_sleep) {
      record = rail(s.record_awake * (CPU_MA[f] + MEM_MA) + IIS_ON_MA)
        + (1 - s.record_awake) * board(XIAO_LIGHT_SLEEP_MA);
    } else {
      const busy = Math.min(1.0, RECORD_BUSY_240 * 240 / f);
      record = rail(WAITI_MA[f] + busy * (CPU_MA[f] - WAITI_MA[f]) + MEM_MA + IIS_ON_MA);
    }
    const awake = rail(CPU_MA[240] + MEM_MA);
    let p = [
      ["boot", s.boot_s, awake],
      ["sensor start", IIS_START_S, record + encoder],
      ["record", s.measure_s, record + encoder],
      ["compute", computeS(s), rail(CPU_MA[s.compute_mhz] + MEM_MA)],
      ["save", s.save_s, awake],
    ];
    // Contacts per cycle of the per-cycle path: every n-th cycle, plus alarms in the cycles that
    // would not send anyway (probability 1 - 1/n). Without alarms c is 1: exactly t / n.
    const n = s.send_every, day = s.interval_s / 86400;
    const c = 1 + s.alarms_per_day * day * (n - 1);
    const wifiMa = board(XIAO_WIFI_MA);
    const wifiWaitMa = s.wifi_wait_ps ? rail(WIFI_AUTO_LIGHT_SLEEP_MA) : wifiMa;
    if (s.radio === "wifi") {
      p.push(["wifi connect", s.wifi_connect_s * c / n, wifiMa]);
      p.push(["wifi wait", s.wifi_wait_s * c / n, wifiWaitMa]);
      p.push(["wifi send", s.wifi_send_s * c / n, wifiMa]);
    } else if (s.radio === "lora" || s.radio === "lora_wifi") {
      const wait = espWaiting(s);
      p.push(["lora tx", loraAirtimeS(s.lora_payload, s.lora_sf) * c / n, rail(LORA_TX_MA[s.lora_dbm]) + wait]);
      p.push(["lora rx", s.lora_rx_s * c / n, rail(LORA_RX_MA) + wait]);
      p.push(["lora wait", s.lora_wait_s * c / n, wait]);
    }
    if (s.radio === "lora_wifi") {
      // Wi-Fi sessions and raw uploads per cycle, as average times at their real currents.
      const uploads = (s.wifi_raw_per_day + s.wifi_suspicion_per_day) * day;
      const sessions = uploads + s.wifi_config_per_day * day;
      p.push(["wifi connect", s.wifi_connect_s * sessions, wifiMa]);
      p.push(["wifi wait", s.wifi_wait_s * sessions, wifiWaitMa]);
      p.push(["wifi send", s.wifi_send_s * sessions, wifiMa]);
      p.push(["wifi upload", s.wifi_raw_bytes / WIFI_BYTES_PER_S * uploads, wifiMa]);
    }
    if (s.clips_per_day) {
      // Spread the clip charge over the cycles as an equivalent 1 s phase.
      p.push(["clips", 1.0, clipMah(s) * 3600 * s.clips_per_day * s.interval_s / 86400]);
    }
    const extras = (s.sensor_gated ? 0 : rail(IIS_PD_MA, ETA_SLEEP))
      + (s.led_in_sleep ? rail(USER_LED_MA) : 0)
      + rail(LORA_SLEEP_MA + CARRIER_SLEEP_MA, ETA_SLEEP) + BATTERY_HW_MA;
    const floor = board(s.sleep === "deep" ? XIAO_DEEP_SLEEP_MA : XIAO_LIGHT_SLEEP_MA);
    p = p.filter((ph) => ph[1] > 0);
    let used = 0;
    for (const ph of p) used += ph[1];
    const rest = s.interval_s - used;
    if (rest < 0) throw new Error("Cycle exceeds interval");
    p.push(["sleep", rest, floor + extras]);
    return p;
  }

  function meanMa(phases) {
    let q = 0, t = 0;
    for (const ph of phases) q += ph[1] * ph[2];
    for (const ph of phases) t += ph[1];
    return q / t;
  }

  function cycleMah(phases, skip = ["sleep"]) {
    let q = 0;
    for (const ph of phases) if (!skip.includes(ph[0])) q += ph[1] * ph[2];
    return q / 3600;
  }

  // Hours until the usable charge is gone. proportional: dQ/dt = -I - k*Q; linear: k of nominal.
  function runtimeHours(s, mah) {
    if (s.self_discharge !== "proportional" && s.self_discharge !== "linear") throw new Error("Check self_discharge");
    const load = meanMa(cycle(s)), charge = s.usable * mah;
    const k = s.self_discharge_pct_month / 100 / HOURS_PER_MONTH;
    if (k === 0) return charge / load;
    if (s.self_discharge === "linear") return charge / (load + k * mah);
    return Math.log1p(k * charge / load) / k;
  }

  const runtimeDays = (s, mah) => runtimeHours(s, mah) / 24;
  const selfDischargeMa = (s, mah) => s.usable * mah / runtimeHours(s, mah) - meanMa(cycle(s));
  const mahPerYear = (s, mah = 7000) => s.usable * mah / runtimeHours(s, mah) * 365.25 * 24;

  const BATTERIES = [2600, 3500, 7000];
  const INTERVALS = [600, 1800, 3600];
  const RADIOS = {
    "Wi-Fi, 3 s connect": { radio: "wifi" },
    "Wi-Fi, 32 s CAN Edge wait": { radio: "wifi", wifi_wait_s: 32 },
    "LoRa SF7, +22 dBm": { radio: "lora" },
    "LoRa SF12, +22 dBm": { radio: "lora", lora_sf: 12 },
  };
  // Radio split and batched sending (decided on 2026-12-21).
  const RADIO_SPLIT = {
    "LoRa SF7 + Wi-Fi on demand": { radio: "lora_wifi" },
    "Wi-Fi, batched every 6th": { radio: "wifi", send_every: 6, alarms_per_day: 0.1 },
    "Wi-Fi, batched every 12th": { radio: "wifi", send_every: 12, alarms_per_day: 0.1 },
  };
  const TUNED = {
    record_mhz: 80, record_light_sleep: true, boot_s: 0.15, esp_sleeps_on_air: true,
    compute_speedup: 1.3, wifi_wait_ps: true,
  };

  const CONSTANTS = {
    V_BAT, ETA_ACTIVE, ETA_SLEEP, CPU_MA, WAITI_MA, MEM_MA, XIAO_DEEP_SLEEP_MA,
    XIAO_LIGHT_SLEEP_MA, XIAO_WIFI_MA, XIAO_V, USER_LED_MA, WIFI_AUTO_LIGHT_SLEEP_MA,
    WIFI_BYTES_PER_S, IIS_ON_MA,
    IIS_PD_MA, IIS_START_S, LORA_TX_MA, LORA_RX_MA, LORA_SLEEP_MA, CARRIER_SLEEP_MA,
    BATTERY_HW_MA, DSP_S_PER_S, RECORD_BUSY_240, CYCLE_WINDOW_S, ORDER_AXIS_S, HOURS_PER_MONTH,
  };

  root.EnergyModel = Object.freeze({
    CONSTANTS, DEFAULTS, BATTERIES, INTERVALS, RADIOS, RADIO_SPLIT, TUNED, scenario, rail, board, loraAirtimeS,
    orderComputeFactor, computeS, clipMah, cycle, meanMa, cycleMah, runtimeHours, runtimeDays,
    selfDischargeMa, mahPerYear,
  });
})(typeof globalThis !== "undefined" ? globalThis : this);
