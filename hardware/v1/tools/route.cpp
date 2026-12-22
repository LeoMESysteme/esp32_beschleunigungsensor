#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <iostream>
#include <map>
#include <queue>
#include <random>
#include <sstream>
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
bool rev_a = false;
struct Pad {
    string n;
    double x, y, w, h;
    int type;
};
// Speed input nodes keep 0.5 mm from other nets' tracks (V1.1 rework plan, R5).
bool sensitive(const string &n)
{
    for (const char *p : {"J3_", "PULSE", "PU_", "IN_", "MID_", "BASE_", "AUX"})
        if (n.rfind(p, 0) == 0)
            return true;
    return false;
}
// Plain square root instead of hypot(), which the optimizer may vectorize with different
// rounding in different call sites; the grid tests must agree between all of them.
double len(double x, double y)
{
    return sqrt(x * x + y * y);
}
// Routing class of a net: its track width and the flags that set its gap to other tracks.
struct Cls {
    double tw;
    bool gnd, sens;
    bool operator==(const Cls &o) const
    {
        return tw == o.tw && gnd == o.gnd && sens == o.sens;
    }
};
// Calls hit(i, l) for every cell i where p blocks a track of class c on layer l (0 F, 1 B,
// 2 In2) and hit(i, 3) where p keeps vias away. Own obstacles only keep vias away.
template <class F>
void cover(const Pad &p, bool own, const Cls &c, F hit)
{
    int cx = round(p.x * 10), cy = round(p.y * 10), w = ceil(p.w * 5) + 6, h = ceil(p.h * 5) + 6;
    for (int y = max(0, cy - h); y <= min(H - 1, cy + h); y++)
        for (int x = max(0, cx - w); x <= min(W - 1, cx + w); x++) {
            int i = x + y * W;
            double dx = abs(x * .1 - p.x), dy = abs(y * .1 - p.y);
            bool disk = p.type >= 3 && p.type != 7 && p.type != 8 && p.type != 10;
            double d =
                disk ? len(dx, dy) - p.w / 2 : len(max(0., dx - p.w / 2), max(0., dy - p.h / 2));
            if (d < (rev_a && own && (p.type == 0 || p.type == 10) ? .36
                     : rev_a                                       ? .46
                                                                   : .47) &&
                (!own || p.type != 3 && p.type != 4))
                hit(i, 3);
            if (p.type == 7 || own)
                continue;
            bool track = p.type == 3 || p.type == 4 || p.type == 6;
            double gap = track && p.n != "GND" && !c.gnd && two_layer && sensitive(p.n) != c.sens
                             ? .5
                         : rev_a ? (track ? .149999 : .155)
                                 : .166;
            if (d < c.tw / 2 + gap) {
                if (p.type != 4 && p.type != 6 && p.type != 8 && p.type != 9 && p.type != 10)
                    hit(i, 0);
                if (p.type != 0 && p.type != 3 && p.type != 6)
                    hit(i, 1);
                if (p.type == 1 || p.type == 5 || p.type == 6 || p.type == 8 || p.type == 9)
                    hit(i, 2);
            }
        }
}
vector<Pad> obs;  // fixed obstacles from stdin
map<string, vector<int>> pads;
bool through[N];
long long state[3 * N + 1];
int parent_[3 * N + 1];
bool blocked[3 * N], via[N];
int dir[] = {1, -1, W, -W, W - 1, W + 1, -W + 1, -W - 1};
// Negotiated congestion (PathFinder): every net routes through the other nets' routes at a
// cost that grows each pass, and nodes that stay shared collect a history cost.
vector<Cls> classes;
vector<vector<int>> occ;  // per class: number of other nets whose route blocks the node
vector<int> vocc(N), hist(3 * N), vhist(N);
struct Net {
    string n;
    double tw;
    int k;              // class index
    vector<char> hard;  // blocked (3 N) and via (N) from the fixed obstacles
    vector<Pad> items;  // route: one track item per cell, and vias
    vector<string> out, fails;
    vector<int> nodes, vias;  // nodes entered and via cells, for the conflict check
    vector<vector<int>> fp;   // nodes the route blocks, per class
    vector<int> fpv;          // cells where the route keeps vias away
};
vector<Net> nets;
using Item = pair<long long, int>;
int dist(int a, int b)
{
    int x = abs(X(a) - X(b)), y = abs(Y(a) - Y(b));
    return max(x, y) * 10 + min(x, y) * 4;
}
// Adds (s = 1) or removes (s = -1) the footprint of net e's route.
void apply(Net &e, int s)
{
    for (size_t k = 0; k < classes.size(); k++)
        for (int j : e.fp[k])
            occ[k][j] += s;
    for (int i : e.fpv)
        vocc[i] += s;
}
void footprint(Net &e)
{
    static vector<int> seen(4 * N, -1);
    static int tag = 0;
    e.fp.assign(classes.size(), {});
    e.fpv.clear();
    for (size_t k = 0; k < classes.size(); k++) {
        tag++;
        for (auto &p : e.items)
            cover(p, false, classes[k], [&](int i, int l) {
                int j = i + l * N;
                if (seen[j] == tag || (l == 3 && k))
                    return;
                seen[j] = tag;
                if (l == 3)
                    e.fpv.push_back(i);
                else
                    e.fp[k].push_back(j);
            });
    }
}
// Routes net e. Other nets' routes cost pres per net and node plus the node's history cost,
// or block like fixed obstacles when pres < 0.
void route(Net &e, double pres)
{
    copy(e.hard.begin(), e.hard.begin() + 3 * N, blocked);
    copy(e.hard.begin() + 3 * N, e.hard.end(), via);
    e.items.clear(), e.out.clear(), e.fails.clear(), e.nodes.clear(), e.vias.clear();
    const string &n = e.n;
    double tw = e.tw;
    auto &oc = occ[e.k];
    // Extra cost of entering node j or of a via at cell i, or -1 if it is not allowed. As in
    // PathFinder, the history cost also scales the present congestion cost.
    auto extra = [&](int j) -> long long {
        return pres < 0 ? (oc[j] ? -1 : 0) : hist[j] + llround((10 + hist[j]) * pres * oc[j]);
    };
    auto vextra = [&](int i) -> long long {
        return pres < 0 ? (vocc[i] ? -1 : 0) : vhist[i] + llround((10 + vhist[i]) * pres * vocc[i]);
    };
    auto addVia = [&](int a) {
        e.out.push_back(n + " V " + to_string(X(a)) + " " + to_string(Y(a)));
        e.items.push_back({n, X(a) * .1, Y(a) * .1, .6, .6, 5});
        e.vias.push_back(a % N);
        cover(e.items.back(), true, classes[e.k], [](int i, int l) {
            if (l == 3)
                via[i] = true;
        });
    };
    vector<int> left = pads[n], tree;
    bool ground = n == "GND";
    const int sink = 3 * N;  // GND: reached any cell that takes a via
    if (!ground) {
        tree.push_back(left[0]);
        left.erase(left.begin());
    }
    vector<char> connected(ground ? 3 * N : 0);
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
        fill(state, state + 3 * N + 1, (long long)4e18);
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
            if (i == sink || (rev_a && ground && connected[i]) ||
                !ground && (i == t || t < N && through[t] && i % N == t)) {
                end = i == sink ? parent_[sink] : i;
                break;
            }
            if (val > state[i] + (ground ? 0 : dist(i, t)))
                continue;
            if (ground && !via[i % N]) {
                long long x = vextra(i % N);
                if (x >= 0 && state[i] + x < state[sink]) {
                    state[sink] = state[i] + x;
                    parent_[sink] = i;
                    q.push({state[sink], sink});
                }
            }
            for (int l = 0; l <= 9; l++) {
                if (l >= 8 && (ground || via[i % N]))
                    continue;
                int j = l >= 8 ? (i + (l - 7) * N) % (3 * N) : i + dir[l];
                if (j < 0 || j >= (two_layer ? 2 : 3) * N || X(j) < 3 || X(j) > 545 || Y(j) < 3 ||
                    Y(j) > 295 || blocked[j])
                    continue;
                long long x = extra(j), v = l >= 8 ? vextra(i % N) : 0;
                if (x < 0 || v < 0)
                    continue;
                long long c = state[i] + x + v +
                              (l >= 8 ? (j >= N + N ? 550 : 330)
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
            e.fails.push_back("FAIL " + n + " " + to_string(X(t)) + " " + to_string(Y(t)));
            continue;
        }
        if (ground && (!rev_a || !connected[end]))
            addVia(end);
        int last = end;
        for (int j = end; j >= 0; j = parent_[j]) {
            if (ground)
                connected[j] = 1;
            tree.push_back(j);
            int a = parent_[j];
            if (a < 0)
                break;
            e.nodes.push_back(j);
            if (j / N != a / N) {
                addVia(j);
                last = a;
                continue;
            }
            e.items.push_back({n, X(j) * .1, Y(j) * .1, tw, tw, j >= N + N ? 6 : j >= N ? 4 : 3});
            if (parent_[a] == -1 || a - parent_[a] != j - a) {
                ostringstream s;
                s << n << " "
                  << (j >= N + N ? "In2"
                      : j >= N   ? "B"
                                 : "F")
                  << " " << X(last) << " " << Y(last) << " " << X(a) << " " << Y(a) << " " << tw;
                e.out.push_back(s.str());
                last = a;
            }
        }
    }
    footprint(e);
}
// Counts the nodes and via cells of net e that other nets' routes block, adding h to their
// history cost.
int conflicts(Net &e, int h)
{
    apply(e, -1);
    int c = 0;
    for (int j : e.nodes)
        if (occ[e.k][j])
            c++, hist[j] += h;
    for (int i : e.vias)
        if (vocc[i])
            c++, vhist[i] += h;
    apply(e, 1);
    return c;
}
void addVia(int a, string n)
{
    cout << n << " V " << X(a) << " " << Y(a) << endl;
    obs.push_back({n, X(a) * .1, Y(a) * .1, .6, .6, 5});
    cover(obs.back(), true, {.16, false, false}, [](int i, int l) {
        if (l == 3)
            via[i] = true;
    });
}
// Place one GND via next to every signal via, so return current can change layers.
void stitch()
{
    fill(blocked, blocked + 3 * N, false);
    fill(via, via + N, false);
    for (auto &p : obs)
        cover(p, p.n == "GND", {.16, true, false},
              [](int i, int l) { (l == 3 ? via[i] : blocked[i + l * N]) = true; });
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
    int placed = 0, requested = 0;
    for (auto &v : signal) {
        if (rev_a) {
            // Reserve extra return vias for fast buses lacking a nearby ground via.
            if (v.n != "SCK" && v.n != "MISO" && v.n != "MOSI" && v.n != "HEAD_CS" &&
                v.n.rfind("SD_", 0) != 0 && v.n.rfind("SENSOR_", 0) != 0)
                continue;
            if (any_of(obs.begin(), obs.end(), [&](const Pad &p) {
                    return p.n == "GND" && p.type == 5 && len(v.x - p.x, v.y - p.y) <= 2.;
                }))
                continue;
        }
        requested++;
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
        // The SD fanout leaves no clean return here. KiCad reassigns this
        // optional stitching via to SD_3V3 after filling, leaving it dangling.
        if (rev_a && best == pos(33.1, 15.9))
            best = -1;
        if (best >= 0) {
            addVia(best, "GND");
            placed++;
        } else
            cerr << "NOSTITCH " << v.n << " " << v.x << " " << v.y << endl;
    }
    cerr << "stitched " << placed << " of " << requested << endl;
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
    rev_a = pads.count("BAT_PROT") != 0 || getenv("PCB_REV_A") != nullptr;  // set by reroute.py
    vector<string> rest;
    for (auto &it : pads)
        rest.push_back(it.first);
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
        shuffle(rest.begin(), rest.end(), mt19937(atoi(argv[1])));
    // The seed and order only set the routing order within each pass, and the track widths.
    auto add = [&](const string &n, double tw) {
        if (rev_a && tw == .16)
            tw = .15;
        if (n == "SW1" || n == "SW2" || n == "VBUCK" || n.rfind("BAT_", 0) == 0)
            tw = .30;
        Cls c{tw, two_layer && n == "GND", two_layer && sensitive(n)};
        int k = int(find(classes.begin(), classes.end(), c) - classes.begin());
        if (k == (int)classes.size())
            classes.push_back(c);
        nets.push_back({n, tw, k});
    };
    for (string n : first) {
        auto f = find(rest.begin(), rest.end(), n);
        if (f == rest.end())
            continue;
        rest.erase(f);
        add(n, n == "VS" || n == "V5" || n == "VBUS" ? .24 : n == "V3" ? .2 : .16);
    }
    for (string n : rest)
        add(n, n == "SW_M" || n == "SW_E" || n == "VMEAS" || n == "VENC" ? .24 : .16);
    occ.assign(classes.size(), vector<int>(3 * N));
    for (auto &e : nets) {
        e.hard.assign(4 * N, 0);
        for (auto &o : obs)
            cover(o, o.n == e.n, classes[e.k], [&](int i, int l) { e.hard[i + l * N] = 1; });
    }
    // Negotiate until no node is shared, then reroute nets still in conflict without sharing.
    int pass = 0, bad = 0;
    const int limit = rev_a ? 75 : 60;
    for (double pres = .5; pass < limit;
         pass++, pres = rev_a ? min(pres * 1.20, 800.) : min(pres * 1.5, 1000.)) {
        for (auto &e : nets) {
            if (rev_a && pass > 8 && pass % 12 != 0 && !conflicts(e, 0))
                continue;
            if (pass)
                apply(e, -1);
            route(e, pres);
            apply(e, 1);
        }
        bad = 0;
        for (auto &e : nets)
            bad += conflicts(e, rev_a ? 20 : 5) > 0;
        if (!bad)
            break;
    }
    if (bad) {
        vector<Net *> redo;
        for (auto &e : nets)
            if (conflicts(e, 0))
                redo.push_back(&e);
        for (auto e : redo)
            apply(*e, -1);
        for (auto e : redo) {
            route(*e, -1);
            apply(*e, 1);
        }
    }
    // Reroute every net once more without history costs, against the others' final routes. Its
    // old route stays free, so this mostly shortens it; keep the old one if a pin fails anyway.
    for (auto &e : nets) {
        Net keep = e;
        apply(e, -1);
        route(e, -1);
        if (e.fails.size() > keep.fails.size())
            e = move(keep);
        apply(e, 1);
    }
    cerr << "negotiated " << min(pass + 1, limit) << " passes, " << bad << " nets rerouted" << endl;
    for (auto &e : nets) {
        for (auto &l : e.out)
            cout << l << endl;
        for (auto &l : e.fails)
            cerr << l << endl;
        obs.insert(obs.end(), e.items.begin(), e.items.end());
    }
    if (two_layer || rev_a)
        stitch();
}
