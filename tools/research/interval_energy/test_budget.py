"""Checks of the interval energy model. Run from this folder: python -B -m unittest test_budget"""
import io
import unittest
from dataclasses import replace
from pathlib import Path

from budget import (BATTERIES, CPU_DUAL_MA, CPU_MA, DUAL_CORE_SPEEDUP, MEM_MA, RADIO_SPLIT, RADIOS, TUNED, WIFI_BYTES_PER_S,
                    XIAO_WIFI_MA, Scenario, board, compute_s, cycle, cycle_mah, lever_rows,
                    lora_airtime_s, mean_ma, order_compute_factor, phase_table, runtime_days,
                    scenarios_csv, self_discharge_ma, tables)


class Accounting(unittest.TestCase):
    def test_phases_fill_the_interval(self):
        for s in (Scenario(), Scenario(radio="lora", interval_s=3600),
                  Scenario(radio="none", sleep="light"), Scenario(clips_per_day=4),
                  Scenario(radio="lora_wifi", wifi_config_per_day=1),
                  Scenario(send_every=6, alarms_per_day=3)):
            self.assertAlmostEqual(sum(t for t, _ in cycle(s).values()), s.interval_s)

    def test_runtime_formula(self):
        s = Scenario(self_discharge_pct_month=0, usable=1)
        self.assertAlmostEqual(runtime_days(s, 1000), 1000 / mean_ma(cycle(s)) / 24)
        # Linear: 2 %/month of 7 Ah nominal is 140 mAh per 730.5 h.
        self.assertAlmostEqual(self_discharge_ma(Scenario(self_discharge="linear"), 7000),
                               140 / 730.5)

    def test_proportional_self_discharge_matches_integration(self):
        s = Scenario(interval_s=3600)
        load, charge, k = mean_ma(cycle(s)), s.usable * 7000, 0.02 / 730.5
        hours, step = 0, 1.0
        while charge > 0:
            charge -= (load + k * charge) * step
            hours += step
        self.assertAlmostEqual(runtime_days(s, 7000), hours / 24, delta=0.1)
        linear = runtime_days(replace(s, self_discharge="linear"), 7000)
        none = runtime_days(replace(s, self_discharge_pct_month=0), 7000)
        self.assertLess(linear, runtime_days(s, 7000))
        self.assertLess(runtime_days(s, 7000), none)

    def test_cycle_charge_is_independent_of_interval(self):
        short, long = cycle(Scenario()), cycle(Scenario(interval_s=3600))
        self.assertAlmostEqual(cycle_mah(short), cycle_mah(long))
        self.assertLess(mean_ma(long), mean_ma(short))

    def test_invalid_scenarios(self):
        for bad in (dict(interval_s=5), dict(radio="ble"), dict(sleep="hibernate"),
                    dict(send_every=0), dict(lora_dbm=17), dict(record_awake=0),
                    dict(compute_cores=0), dict(compute_cores=3),
                    dict(alarms_per_day=-1), dict(radio="lora_wifi", wifi_raw_per_day=-1),
                    dict(wifi_suspicion_per_day=-1), dict(wifi_raw_bytes=-1)):
            with self.assertRaises(ValueError):
                runtime_days(Scenario(**bad), 7000)
        with self.assertRaises(ValueError):
            runtime_days(Scenario(self_discharge="exponential"), 7000)


class OrderAnalysisInputs(unittest.TestCase):
    def test_measurement_is_the_cycle_window(self):
        # order-analysis-design.md section 4: 106,496 samples at 10 kHz.
        self.assertAlmostEqual(Scenario().measure_s, 106496 / 10e3, places=2)

    def test_compute_time_is_the_measured_one(self):
        # bearing-core.md, measured on the board on 2026-12-23: 2.324 s for the features and
        # spectra of all axes and 0.435 s per axis with order analysis.
        for axes in (0, 1, 3):
            s = Scenario(compute_factor=order_compute_factor(axes))
            self.assertAlmostEqual(compute_s(s), 2.324 + 0.435 * axes)
            # The optimisations are part of the measured times: the tuned firmware is not faster.
            self.assertAlmostEqual(compute_s(replace(s, **TUNED)), compute_s(s))
        self.assertAlmostEqual(order_compute_factor(1), 1.19, places=2)
        self.assertAlmostEqual(order_compute_factor(3), 1.56, places=2)
        # One axis alone: a third of the features and one diagnosis.
        alone = Scenario(compute_factor=order_compute_factor(1, 1))
        self.assertAlmostEqual(compute_s(alone), 2.324 / 3 + 0.435)

    def test_both_cores(self):
        # Shorter by the assumed speed-up, at the datasheet current of two busy cores.
        one, two = Scenario(), Scenario(compute_cores=2)
        self.assertAlmostEqual(compute_s(one) / compute_s(two), DUAL_CORE_SPEEDUP)
        self.assertAlmostEqual(cycle(two)["compute"][1] / cycle(one)["compute"][1],
                               (CPU_DUAL_MA[240] + MEM_MA) / (CPU_MA[240] + MEM_MA))


class ColdCapacity(unittest.TestCase):
    def test_runtime_drop_depends_on_self_discharge(self):
        # 60 % instead of 85 % usable: without self-discharge the runtime falls by the
        # capacity ratio, 29.4 %. Self-discharge in proportion to the remaining charge
        # takes less from a smaller charge, so long runtimes fall by less.
        ratio = 1 - 0.60 / 0.85
        none = Scenario(self_discharge_pct_month=0)
        self.assertAlmostEqual(1 - runtime_days(replace(none, usable=0.60), 7000)
                               / runtime_days(none, 7000), ratio)
        drops = []
        for kw in (dict(), dict(radio="lora", interval_s=3600, **TUNED)):
            s = Scenario(**kw)
            drops.append(1 - runtime_days(replace(s, usable=0.60), 7000) / runtime_days(s, 7000))
        self.assertLess(drops[1], drops[0])
        self.assertLess(drops[0], ratio)
        self.assertGreater(drops[1], 0.20)


class LoRaAirtime(unittest.TestCase):
    def test_semtech_formula(self):
        # SF7, 125 kHz, CR 4/5, explicit header, CRC, 8 preamble symbols, 50 B:
        # 8 + 4.25 + 8 + ceil(416 / 28) * 5 = 95.25 symbols of 1.024 ms.
        self.assertAlmostEqual(lora_airtime_s(50, 7), 95.25 * 1.024e-3)
        # SF12 uses low data rate optimisation: ceil(396 / 40) * 5 = 50 payload symbols.
        self.assertAlmostEqual(lora_airtime_s(50, 12), 70.25 * 32.768e-3)
        # Plan, section 6: 222 B at SF7 in about 0.37 s.
        self.assertAlmostEqual(lora_airtime_s(222, 7), 0.35, delta=0.03)


class RadioSplit(unittest.TestCase):
    def test_wifi_sessions_are_averaged_over_the_cycles(self):
        # 1.1 sessions a day (raw plus suspicion), each connect, send and a 1.6 MB upload.
        s = Scenario(radio="lora_wifi")
        wifi = sum(t * i for k, (t, i) in cycle(s).items() if k.startswith("wifi")) / 3600
        session = board(XIAO_WIFI_MA) * (3.0 + 0.2 + 1.6e6 / WIFI_BYTES_PER_S) / 3600
        self.assertAlmostEqual(wifi * 86400 / s.interval_s, 1.1 * session)

    def test_limiting_cases(self):
        lora = Scenario(radio="lora", **TUNED)
        quiet = replace(lora, radio="lora_wifi", wifi_raw_per_day=0, wifi_suspicion_per_day=0)
        self.assertAlmostEqual(runtime_days(quiet, 7000), runtime_days(lora, 7000))
        split = replace(lora, radio="lora_wifi")
        self.assertLess(runtime_days(split, 7000), runtime_days(lora, 7000))
        self.assertGreater(runtime_days(split, 7000),
                           runtime_days(Scenario(radio="wifi", **TUNED), 7000))

    def test_alarms_with_batching(self):
        wifi = Scenario()
        # Without batching an alarm cycle sends anyway; an alarm in every cycle undoes it.
        self.assertEqual(cycle(replace(wifi, alarms_per_day=5)), cycle(wifi))
        every = replace(wifi, send_every=6, alarms_per_day=86400 / wifi.interval_s)
        self.assertAlmostEqual(runtime_days(every, 7000), runtime_days(wifi, 7000))
        batched = replace(wifi, send_every=6)
        self.assertLess(runtime_days(replace(batched, alarms_per_day=1), 7000),
                        runtime_days(batched, 7000))


class Levers(unittest.TestCase):
    def test_directions(self):
        base = Scenario()
        better = [dict(radio="lora"), dict(record_mhz=80),
                  dict(record_light_sleep=True), dict(measure_s=5), dict(send_every=6),
                  dict(boot_s=0.15), dict(compute_speedup=1.3), dict(compute_cores=2),
                  dict(wifi_connect_s=1)]
        for change in better:
            self.assertGreater(runtime_days(replace(base, **change), 7000),
                               runtime_days(base, 7000), change)
        worse = [dict(sleep="light"), dict(compute_mhz=80), dict(encoder_w=0.25),
                 dict(wifi_wait_s=32), dict(clips_per_day=1), dict(led_in_sleep=True)]
        for change in worse:
            self.assertLess(runtime_days(replace(base, **change), 7000),
                            runtime_days(base, 7000), change)

    def test_all_levers_save_charge(self):
        for interval in (600, 3600):
            for label, kind, saved, gain in lever_rows(interval):
                self.assertGreater(saved, 0, label)
                self.assertGreater(gain, -1e-9, label)

    def test_self_discharge_limits_large_batteries(self):
        s = Scenario(interval_s=3600)
        ratio = runtime_days(s, 7000) / runtime_days(s, 3500)
        self.assertLess(ratio, 2)


class Outputs(unittest.TestCase):
    def test_tables_and_csv_render(self):
        out = io.StringIO()
        tables(out)
        self.assertIn("| Wi-Fi, 3 s connect | 10 min |", out.getvalue())
        out = io.StringIO()
        scenarios_csv(out)
        rows = out.getvalue().splitlines()
        self.assertEqual(len(rows), 1 + (len(RADIOS) + len(RADIO_SPLIT)) * 2 * 4 * 3)
        self.assertEqual(rows[0].count(","), 5 + len(BATTERIES))


class Document(unittest.TestCase):
    def test_budget_page_matches_the_model(self):
        page = Path(__file__).resolve().parents[3] / "docs/firmware/interval-energy-budget.md"
        lines = set(page.read_text(encoding="utf-8").splitlines())
        for render in (tables, phase_table):
            out = io.StringIO()
            render(out)
            missing = [l for l in out.getvalue().splitlines() if l.strip() and l not in lines]
            self.assertEqual(missing, [], f"rerun budget.py and update the page: {missing[:3]}")


if __name__ == "__main__":
    unittest.main()
