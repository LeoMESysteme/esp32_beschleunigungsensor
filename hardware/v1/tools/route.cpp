#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <iostream>
#include <map>
#include <queue>
#include <random>
#include <set>
#include <string>
#include <vector>
using namespace std;
const int W = 550, H = 300, N = W * H;
int X(int i)
{
    return (i % W);
}
int Y(int i)
{
    return (i % N) / W;
}
int pos(double x, double y)
{
    return (int)round(y * 10) * W + int(round(x * 10));
}
// Obstacle types: 0 SMD pad on F, 1 through hole, 3 F track, 4 B track, 5 via or hole,
// 6 In2 track, 7 via keepout, 8 rectangular and 9 round keepout for B, In2 and vias,
// 10 SMD pad on B.
// With PCB_V11_LAYOUT set, In2 stays a solid GND plane: the router uses F and B only,
// keeps speed input nodes 0.5 mm from other tracks and stitches GND vias to signal vias.
// That mode does not yet route the V1 placement; it is meant for the V1.1 placement.
// V3 uses 0.2 mm so that it leaves the 0.4 mm pitch DF40 pads between their neighbours.
const bool two_layer = getenv("PCB_V11_LAYOUT") != nullptr;
struct Pad {
    string n;
    double x, y, w, h;
    int type;
};
// Speed input nodes keep 0.5 mm from other nets' tracks (V1.1 rework plan, R5).
bool sensitive(const string &n)
{
    for (const char *p : {"J3_", "PULSE", "PU_", "MID_", "BASE_", "AUX"})
        if (n.rfind(p, 0) == 0)
            return true;
    return false;
}
vector<Pad> obs;
map<string, vector<int>> pads;
bool through[N];
int state[3 * N], parent_[3 * N];
bool blocked[3 * N], via[N];
int dir[] = {1, -1, W, -W, W - 1, W + 1, -W + 1, -W - 1};
void block(const Pad &p, string net, double tw)
{
    bool own = p.n == net;
    int cx = round(p.x * 10), cy = round(p.y * 10), w = ceil(p.w * 5) + 6, h = ceil(p.h * 5) + 6;
    for (int y = max(0, cy - h); y <= min(H - 1, cy + h); y++)
        for (int x = max(0, cx - w); x <= min(W - 1, cx + w); x++) {
            int i = x + y * W;
            double dx = abs(x * .1 - p.x), dy = abs(y * .1 - p.y);
            bool disk = p.type >= 3 && p.type != 7 && p.type != 8 && p.type != 10;
            double d = disk ? hypot(dx, dy) - p.w / 2
                            : hypot(max(0., dx - p.w / 2), max(0., dy - p.h / 2));
            if (d < .47 && (!own || p.type != 3 && p.type != 4))
                via[i] = true;
            if (p.type == 7)
                continue;
            bool track = p.type == 3 || p.type == 4 || p.type == 6;
            double gap = track && p.n != "GND" && net != "GND" && two_layer &&
                                 sensitive(p.n) != sensitive(net)
                             ? .5
                             : .166;
            if (!own && d < tw / 2 + gap) {
                if (p.type != 4 && p.type != 6 && p.type != 8 && p.type != 9 && p.type != 10)
                    blocked[i] = true;
                if (p.type != 0 && p.type != 3 && p.type != 6)
                    blocked[i + N] = true;
                if (p.type == 1 || p.type == 5 || p.type == 6 || p.type == 8 || p.type == 9)
                    blocked[i + N + N] = true;
            }
        }
}
using Item = pair<int, int>;
int dist(int a, int b)
{
    int x = abs(X(a) - X(b)), y = abs(Y(a) - Y(b));
    return max(x, y) * 10 + min(x, y) * 4;
}
void addVia(int a, string n)
{
    cout << n << " V " << X(a) << " " << Y(a) << endl;
    obs.push_back({n, X(a) * .1, Y(a) * .1, .6, .6, 5});
    block(obs.back(), n, .16);
}
bool route(string n, double tw)
{
    fill(blocked, blocked + 3 * N, false);
    fill(via, via + N, false);
    for (auto &p : obs)
        block(p, n, tw);
    vector<int> left = pads[n], tree;
    bool ground = n == "GND";
    if (!ground) {
        tree.push_back(left[0]);
        left.erase(left.begin());
    }
    while (!left.empty()) {
        int best = 1e9, t = 0;
        if (!ground)
            for (int a : tree)
                for (int b : left)
                    if (dist(a, b) < best)
                        best = dist(a, b), t = b;
        if (ground)
            t = left.back();
        left.erase(find(left.begin(), left.end(), t));
        priority_queue<Item, vector<Item>, greater<Item>> q;
        fill(state, state + 3 * N, 100000000);
        auto start = [&](int a) {
            state[a] = 0;
            parent_[a] = -1;
            q.push({dist(a, t), a});
        };
        if (ground)
            start(t);
        else
            for (int a : tree) {
                start(a);
                if (through[a % N]) {
                    start((a + N) % (3 * N));
                    start((a + N + N) % (3 * N));
                }
            }
        int end = -1;
        while (!q.empty()) {
            auto [val, i] = q.top();
            q.pop();
            if (ground ? !via[i % N] : (i == t || t < N && through[t] && i % N == t)) {
                end = i;
                break;
            }
            if (!ground && val > state[i] + dist(i, t))
                continue;
            for (int l = 0; l <= 9; l++) {
                if (l >= 8 && (ground || via[i % N]))
                    continue;
                int j = l >= 8 ? (i + (l - 7) * N) % (3 * N) : i + dir[l];
                if (j < 0 || j >= (two_layer ? 2 : 3) * N || X(j) < 3 || X(j) > 545 || Y(j) < 3 ||
                    Y(j) > 295 || blocked[j])
                    continue;
                int c =
                    state[i] + (l >= 8 ? (j >= N + N ? 550 : 330)
                                       : (i >= N + N ? 3 : 0) + (l < 4 ? 10 : 14) +
                                             (parent_[i] >= 0 && i - parent_[i] != j - i ? 27 : 0));
                if (c < state[j]) {
                    state[j] = c;
                    parent_[j] = i;
                    q.push({c + (ground ? 0 : dist(j, t)), j});
                }
            }
        }
        if (end < 0) {
            cerr << "FAIL " << n << " " << X(t) << " " << Y(t) << endl;
            continue;
        }
        if (ground)
            addVia(end, n);
        int last = end;
        for (int j = end; j >= 0; j = parent_[j]) {
            tree.push_back(j);
            int a = parent_[j];
            if (a < 0)
                break;
            if (j / N != a / N) {
                addVia(j, n);
                last = a;
                continue;
            }
            obs.push_back({n, X(j) * .1, Y(j) * .1, tw, tw, j >= N + N ? 6 : j >= N ? 4 : 3});
            if (parent_[a] == -1 || a - parent_[a] != j - a) {
                cout << n << " "
                     << (j >= N + N ? "In2"
                         : j >= N   ? "B"
                                    : "F")
                     << " " << X(last) << " " << Y(last) << " " << X(a) << " " << Y(a) << " " << tw
                     << endl;
                last = a;
            }
        }
    }
    return true;
}
// Place one GND via next to every signal via, so return current can change layers.
void stitch()
{
    fill(blocked, blocked + 3 * N, false);
    fill(via, via + N, false);
    for (auto &p : obs)
        block(p, "GND", .16);
    vector<char> inside(N, 0);
    vector<int> todo;
    for (int a : pads["GND"]) {
        a %= N;
        if (!inside[a]) {
            inside[a] = 1;
            todo.push_back(a);
        }
    }
    while (!todo.empty()) {
        int i = todo.back();
        todo.pop_back();
        for (int k = 0; k < 4; k++) {
            int j = i + dir[k];
            if (j < 0 || j >= N || X(j) < 3 || X(j) > 545 || Y(j) < 3 || Y(j) > 295 || inside[j] ||
                (blocked[j] && blocked[j + N]))
                continue;
            inside[j] = 1;
            todo.push_back(j);
        }
    }
    vector<Pad> signal;
    for (auto &p : obs)
        if (p.type == 5 && p.n != "-" && p.n != "GND")
            signal.push_back(p);
    int placed = 0;
    for (auto &v : signal) {
        int c = pos(v.x, v.y), best = -1, bd = 1e9;
        for (int dy = -20; dy <= 20; dy++)
            for (int dx = -20; dx <= 20; dx++) {
                int r2 = dx * dx + dy * dy;
                if (r2 < 81 || r2 > 400)
                    continue;
                int i = c + dy * W + dx;
                if (i < 0 || i >= N || !inside[i] || via[i] || blocked[i] || blocked[i + N])
                    continue;
                if (r2 < bd)
                    bd = r2, best = i;
            }
        if (best >= 0) {
            addVia(best, "GND");
            placed++;
        } else
            cerr << "NOSTITCH " << v.n << " " << v.x << " " << v.y << endl;
    }
    cerr << "stitched " << placed << " of " << signal.size() << endl;
}
int main(int argc, char **argv)
{
    Pad p;
    while (cin >> p.n >> p.x >> p.y >> p.w >> p.h >> p.type) {
        obs.push_back(p);
        if (p.type == 1 && p.n != "-")
            through[pos(p.x, p.y)] = true;
        if (p.n != "-" && !(p.n == "GND" && p.type == 1))
            pads[p.n].push_back(pos(p.x, p.y) + (p.type == 10 ? N : 0));
    }
    vector<string> nets;
    for (auto &it : pads)
        nets.push_back(it.first);
    vector<string> first = {"VS",    "GND",  "MID",   "SW_E", "SW_M",   "STRAP",   "ENC_RAW",
                            "PULSE", "PU",   "VMEAS", "VENC", "SCK_IO", "MOSI_IO", "CS1_IO",
                            "SCK",   "MOSI", "MISO",  "CS1",  "V3",     "RPM",     "SCL",
                            "SDA",   "VBUS", "V5",    "TX"};
    if (argc > 2) {
        first.clear();
        for (int i = 2; i < argc; i++)
            first.push_back(argv[i]);
    }
    if (argc > 1)
        shuffle(nets.begin(), nets.end(), mt19937(atoi(argv[1])));
    for (string n : first) {
        auto f = find(nets.begin(), nets.end(), n);
        if (f == nets.end())
            continue;
        nets.erase(f);
        route(n, n == "VS" || n == "V5" || n == "VBUS" ? .24 : n == "V3" ? .2 : .16);
    }
    for (string n : nets)
        route(n, n == "SW_M" || n == "SW_E" || n == "VMEAS" || n == "VENC" ? .24 : .16);
    if (two_layer)
        stitch();
}
