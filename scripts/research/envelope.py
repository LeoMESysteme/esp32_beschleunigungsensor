"""SciPy reference for the D4 module and the significant replay amplitudes."""

import numpy as np
from scipy import signal

from scripts import window_stats

RATE = window_stats.OUTPUT_RATE_HZ
DECIMATION = 10
WINDOW = RATE // DECIMATION
FFT = 1024
SETTLE = 1000

# With an Fs/4 mixer, all supported positive carrier frequencies (100–4500 Hz)
# move to -2400..2000 Hz. The negative-frequency image starts at +/-2600 Hz.
# ellipord(2400, 2600, 0.02, 100, fs=RATE) gives order 14.
IMAGE_FILTER = signal.ellip(14, 0.02, 100, 2400, fs=RATE, output="sos")


def modulation_ramp(x_counts, taps, amplitude):
    """The native-count ramp of replay.narrowband_trials, with the same project FIR."""
    time = np.arange(len(x_counts)) / window_stats.INPUT_RATE_HZ
    ramp = np.clip((time - 32) / 27, 0, 1)
    tone = np.sin(2 * np.pi * 2700 * time) * (1 + 0.6 * np.sin(2 * np.pi * 105 * time))
    return window_stats.resample(x_counts + amplitude * ramp * tone / window_stats.M_S2_PER_COUNT,
                                 taps)


def reference_spectra(values, carrier):
    """Analyze one continuous run. Pass each side of a gap as a separate run."""
    frequencies = np.fft.rfftfreq(FFT, 1 / WINDOW)
    if len(values) < SETTLE + RATE:
        return frequencies, np.zeros((0, frequencies.size))
    bandpass = signal.butter(2, carrier, btype="bandpass", fs=RATE, output="sos")
    lowpass = signal.butter(8, 400, fs=RATE, output="sos")
    filtered = signal.sosfilt(bandpass, values - values[0])
    end = SETTLE + (len(values) - SETTLE) // RATE * RATE
    mixer = np.array([1, -1j, -1, 1j])[np.arange(end) % 4]
    iq = signal.sosfilt(IMAGE_FILTER, filtered[:end] * mixer)
    amplitude = 2 * np.abs(iq)
    demodulated = signal.sosfilt(lowpass, amplitude)[SETTLE:end:DECIMATION]
    rows = demodulated.reshape(-1, WINDOW)
    hann = window_stats.hann(WINDOW)
    spectrum = np.fft.rfft((rows - rows.mean(axis=1, keepdims=True)) * hann, n=FFT)
    power = np.abs(spectrum) ** 2 * (2 / (FFT * np.sum(hann**2)))
    power[:, (0, -1)] *= 0.5
    return frequencies, power
