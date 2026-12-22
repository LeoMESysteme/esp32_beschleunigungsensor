// Lumped model of a deep groove ball bearing with one pit. See PROTOCOL.md.
// Usage: model out.f64 rpm seconds balls ball_mm pitch_mm fault width_mm depth_mm pos_deg load_N
// clearance_um slip seed fault: none, outer, inner, ball. Writes the vertical housing acceleration
// in m/s2 at 50 kHz (integration at 400 kHz, block mean of 8).
// pos_deg is the place of an outer race pit, 0 = centre of the load zone.
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <random>
#include <string>
#include <vector>

namespace {
constexpr double kPi = 3.14159265358979323846;
constexpr double kContact = 8e9, kContactDamping = 300;
constexpr double kInnerMass = 3, kOuterMass = 3;
constexpr double kShaftStiffness = 2e6, kShaftDamping = 1500;
constexpr double kHousingStiffness = 5e7, kHousingDamping = 1500;
#ifndef STEPS_PER_OUTPUT
#define STEPS_PER_OUTPUT 8  // 8 = 400 kHz. The step check uses 16.
#endif
constexpr int kBlock = STEPS_PER_OUTPUT;
constexpr double kStep = 1.0 / (50000.0 * kBlock);

// Distance a sphere of radius r drops at the arc position s from the pit centre.
double drop(double s, double r, double half, double depth)
{
    const double from_edge = half - std::fabs(s);
    if (from_edge <= 0)
        return 0;
    return std::fmin(depth, r - std::sqrt(r * r - from_edge * from_edge));
}
double wrap(double a)
{
    return a - 2 * kPi * std::floor(a / (2 * kPi) + 0.5);
}
}  // namespace

int main(int argc, char **argv)
{
    if (argc != 15)
        return std::fprintf(stderr, "14 arguments expected, see the head of model.cpp\n"), 2;
    const double rpm = std::atof(argv[2]), seconds = std::atof(argv[3]);
    const int balls = std::atoi(argv[4]);
    const double d = std::atof(argv[5]) * 1e-3, pitch = std::atof(argv[6]) * 1e-3;
    const std::string fault = argv[7];
    const double half = std::atof(argv[8]) * 0.5e-3, depth = std::atof(argv[9]) * 1e-3;
    const double pos = std::atof(argv[10]) * kPi / 180, load = std::atof(argv[11]);
    const double clearance = std::atof(argv[12]) * 1e-6, slip = std::atof(argv[13]);
    std::mt19937_64 rng(std::strtoull(argv[14], nullptr, 10));
    std::normal_distribution<double> normal;

    const double r = d / 2, shaft = rpm * 2 * kPi / 60, ratio = d / pitch;
    const double cage = shaft * (1 - ratio) / 2, spin = shaft * (1 - ratio * ratio) / (2 * ratio);
    const double outer_r = (pitch + d) / 2, inner_r = (pitch - d) / 2;
    // Each ball wanders around its cage pocket: first-order noise, time constant one cage pitch.
    const double spacing = 2 * kPi / balls, tau = spacing / cage;
    const double keep = std::exp(-kStep / tau), kick = slip * spacing * std::sqrt(1 - keep * keep);
    std::vector<double> wander(balls, 0.0);
    double xi = 0, yi = -load / kShaftStiffness * 0.1, vxi = 0, vyi = 0, xo = 0, yo = 0, vxo = 0,
           vyo = 0;
    const long settle = std::lround(0.5 / kStep), steps = settle + std::lround(seconds / kStep);
    std::vector<double> out;
    out.reserve((steps - settle) / kBlock + 1);
    double sum = 0;
    for (long n = 0; n < steps; ++n) {
        const double t = n * kStep;
        double fx = 0, fy = 0;
        for (int j = 0; j < balls; ++j) {
            wander[j] = wander[j] * keep + kick * normal(rng);
            const double a = cage * t + spacing * j + wander[j];  // 0 = bottom, load zone centre
            const double ux = std::sin(a), uy = -std::cos(a);
            double gap = clearance / 2;
            if (fault == "outer")
                gap += drop(wrap(a - pos) * outer_r, r, half, depth);
            if (fault == "inner")
                gap += drop(wrap(a - shaft * t) * inner_r, r, half, depth);
            if (fault == "ball" && j == 0) {
                const double b = spin * t;
                gap += drop(wrap(b) * r, r, half, depth) + drop(wrap(b + kPi) * r, r, half, depth);
            }
            const double squeeze = (xi - xo) * ux + (yi - yo) * uy - gap;
            if (squeeze <= 0)
                continue;
            const double rate = (vxi - vxo) * ux + (vyi - vyo) * uy;
            const double f =
                std::fmax(0, kContact * squeeze * std::sqrt(squeeze) + kContactDamping * rate);
            fx += f * ux;
            fy += f * uy;
        }
        // Semi-implicit Euler: velocities first, then positions.
        vxi += kStep * (-fx - kShaftStiffness * xi - kShaftDamping * vxi) / kInnerMass;
        vyi += kStep * (-fy - load - kShaftStiffness * yi - kShaftDamping * vyi) / kInnerMass;
        const double ay = (fy - kHousingStiffness * yo - kHousingDamping * vyo) / kOuterMass;
        vxo += kStep * (fx - kHousingStiffness * xo - kHousingDamping * vxo) / kOuterMass;
        vyo += kStep * ay;
        xi += kStep * vxi;
        yi += kStep * vyi;
        xo += kStep * vxo;
        yo += kStep * vyo;
        if (!std::isfinite(yo))
            return std::fprintf(stderr, "diverged at %g s\n", t), 1;
        if (n >= settle) {
            sum += ay;
            if ((n - settle) % kBlock == kBlock - 1) {
                out.push_back(sum / kBlock);
                sum = 0;
            }
        }
    }
    std::FILE *file = std::fopen(argv[1], "wb");
    if (!file || std::fwrite(out.data(), sizeof(double), out.size(), file) != out.size())
        return 1;
    return std::fclose(file);
}
