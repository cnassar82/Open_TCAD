// core_replay: run dumped SUPREM inputs through the core exactly as SUPREM's
// hook does (suprem_core_oxidation_check), without SUPREM.
//
//   core_replay [options] SEQ [SEQ ...]
//
// A SEQ is a directory of core_in_NNNN.str files written with
// SUPREM4_CORE_DUMP=DIR (one process flow; the first file is the reference
// mesh), or a single .str file (a sequence of one).  Each file's sidecar
// core_in_NNNN.call (parameters and SUPREM4_CORE_* environment of the call)
// is restored before the call; dumps without one use --step-dt and
// --oxide-grid.  Every written mesh is checked again against the SUPREM
// contract (check_suprem) and the M1.4 invariant: no box coupling below
// -0.01 (boundary-conforming Delaunay per region) and no edge below 1 A
// (M1.5); --lenient reports them only.
//
// Options:
//   --every N        replay the first file and every N-th after it (default 1)
//   --step-dt S      step for dumps without a sidecar (s, default 5)
//   --oxide-grid UM  oxide floor for dumps without a sidecar (default 0.04)
//   --keep DIR       keep the written meshes as DIR/<seq>_<file>.str
//   --quiet          one line per sequence
//   --lenient        negative couplings do not fail the sequence
// Exit status: 0 when no call failed and every written mesh passes the check.
#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <sstream>
#include <string>
#include <vector>

#include <unistd.h>

#include "suprem_core/mesh.hpp"
#include "suprem_core/remesh.hpp"
#include "suprem_core/str_file.hpp"
#include "suprem_core/suprem_check.hpp"

extern "C" void suprem_core_set_param(const char *name, double value);
extern "C" void suprem_core_reset(void);
extern "C" int suprem_core_oxidation_check(const char *in, const char *out, double delta_um, double min_coupling,
                                           int force, char *msg, int msglen);
extern "C" int suprem_core_geometry_check(const char *in, const char *out, double delta_um, char *msg, int msglen);

namespace fs = std::filesystem;
using namespace suprem_core;

namespace {

struct Call {
    double delta = 1e-3, min_coupling = -0.5;
    int force = 0, geometry = 0;   // geometry: an etch / deposit call (M1.5)
    std::vector<std::pair<std::string, double>> param;
    std::vector<std::string> env;
    bool sidecar = false;
};

Call read_call(const fs::path &str, double step_dt, double oxide_grid)
{
    Call c;
    fs::path side = str;
    side.replace_extension(".call");
    std::ifstream f(side);
    if (!f) {
        c.param = {{"step_dt_s", step_dt}, {"oxide_grid_um", oxide_grid}};
        return c;
    }
    c.sidecar = true;
    std::string line;
    while (std::getline(f, line)) {
        std::istringstream s(line);
        std::string k;
        s >> k;
        if (k == "delta_um") s >> c.delta;
        else if (k == "min_coupling") s >> c.min_coupling;
        else if (k == "force") s >> c.force;
        else if (k == "geometry") s >> c.geometry;
        else if (k == "param") { std::string n; double v; s >> n >> v; c.param.push_back({n, v}); }
        else if (k == "env") { std::string e; s >> e; c.env.push_back(e); }
    }
    return c;
}

// SUPREM4_CORE_* exactly as recorded (variables of the previous call removed)
void apply_env(const Call &c, std::vector<std::string> &set)
{
    for (const std::string &e : set) unsetenv(e.substr(0, e.find('=')).c_str());
    set.clear();
    for (const std::string &e : c.env) {
        const size_t eq = e.find('=');
        if (eq == std::string::npos) continue;
        setenv(e.substr(0, eq).c_str(), e.substr(eq + 1).c_str(), 1);
        set.push_back(e);
    }
}

}  // namespace

int main(int argc, char **argv)
{
    int every = 1;
    double step_dt = 5, oxide_grid = 0.04;
    std::string keep;
    bool quiet = false, lenient = false;
    std::vector<fs::path> seqs;
    for (int i = 1; i < argc; ++i) {
        std::string a = argv[i];
        auto next = [&]() -> const char * {
            if (i + 1 >= argc) { std::fprintf(stderr, "missing value for %s\n", a.c_str()); std::exit(2); }
            return argv[++i];
        };
        if (a == "--every") every = std::max(1, std::atoi(next()));
        else if (a == "--step-dt") step_dt = std::atof(next());
        else if (a == "--oxide-grid") oxide_grid = std::atof(next());
        else if (a == "--keep") keep = next();
        else if (a == "--quiet") quiet = true;
        else if (a == "--lenient") lenient = true;
        else if (a.rfind("--", 0) == 0) { std::fprintf(stderr, "unknown option %s\n", a.c_str()); return 2; }
        else seqs.push_back(a);
    }
    if (seqs.empty()) {
        std::fprintf(stderr, "usage: core_replay [--every N] [--step-dt S] [--oxide-grid UM] [--keep DIR] [--quiet] SEQ...\n");
        return 2;
    }
    const fs::path tmp = fs::temp_directory_path() / ("core_replay_" + std::to_string(getpid()) + ".str");
    int bad_total = 0;
    std::vector<std::string> env_set;
    for (const fs::path &seq : seqs) {
        std::vector<fs::path> files;
        if (fs::is_directory(seq)) {
            for (const auto &e : fs::directory_iterator(seq)) {
                const std::string n = e.path().filename().string();
                if (n.rfind("core_in_", 0) == 0 && e.path().extension() == ".str") files.push_back(e.path());
            }
            std::sort(files.begin(), files.end());
        } else {
            files.push_back(seq);
        }
        suprem_core_reset();
        int calls = 0, updated = 0, regenerated = 0, failed = 0, invalid = 0, no_sidecar = 0, negative = 0, neg_edges = 0, short_edges = 0;
        double worst = 0;
        const auto t0 = std::chrono::steady_clock::now();
        for (size_t k = 0; k < files.size(); ++k) {
            if (k % every != 0) continue;
            const Call c = read_call(files[k], step_dt, oxide_grid);
            no_sidecar += !c.sidecar;
            apply_env(c, env_set);
            for (const auto &[n, v] : c.param) suprem_core_set_param(n.c_str(), v);
            char msg[4096] = "";
            const int rc = c.geometry ? suprem_core_geometry_check(files[k].c_str(), tmp.c_str(), c.delta, msg, (int)sizeof msg)
                                      : suprem_core_oxidation_check(files[k].c_str(), tmp.c_str(), c.delta, c.min_coupling, c.force, msg,
                                                                    (int)sizeof msg);
            ++calls;
            std::string verdict = "ok";
            if (rc < 0) { ++failed; verdict = "FAILED"; }
            else if (rc == 1) {
                std::strstr(msg, "regenerated") ? ++regenerated : ++updated;
                Mesh out = from_str(read_str(tmp.c_str()));
                SupremCheck sc = check_suprem(out, 3);
                if (!sc.ok()) {
                    ++invalid;
                    verdict = "INVALID: " + (sc.messages.empty() ? std::string("?") : sc.messages.front());
                }
                const Quality q = measure_quality(out);
                worst = std::min(worst, q.worst_coupling);
                double emin = 1e300;   // M1.5: no edge below 1 A
                for (const Triangle &t : out.triangle)
                    for (int j = 0; j < 3; ++j)
                        emin = std::min(emin, std::hypot(out.point[t.v[j]].x - out.point[t.v[(j + 1) % 3]].x,
                                                         out.point[t.v[j]].y - out.point[t.v[(j + 1) % 3]].y));
                if (emin < kResolutionUm) {
                    ++short_edges;
                    if (verdict == "ok") verdict = "SHORT: edge of " + std::to_string(emin * 1e4) + " A";
                }
                if (q.significant_negative > 0) {
                    ++negative;
                    neg_edges += q.significant_negative;
                    if (verdict == "ok") verdict = "NEGATIVE: " + std::to_string(q.significant_negative) + " couplings below -0.01";
                }
                if (!keep.empty()) {
                    fs::create_directories(keep);
                    fs::copy_file(tmp, fs::path(keep) / (seq.filename().string() + "_" + files[k].filename().string()),
                                  fs::copy_options::overwrite_existing);
                }
            }
            if (!quiet || (verdict != "ok" && ((verdict.rfind("NEGATIVE", 0) != 0 && verdict.rfind("SHORT", 0) != 0) || !lenient)))
                std::printf("%s %s: rc %d %s | %s\n", seq.filename().c_str(), files[k].filename().c_str(), rc, verdict.c_str(), msg);
        }
        const double sec = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
        const int bad = failed + invalid + (lenient ? 0 : negative + short_edges);
        bad_total += bad;
        std::printf("%s %s: %d calls (%d updated, %d regenerated, %d failed, %d invalid, %d with negative couplings / %d edges, %d with edges < resolution), "
                    "worst coupling %.3g, %.1f s%s\n",
                    bad ? "FAIL" : "PASS", seq.string().c_str(), calls, updated, regenerated, failed, invalid, negative, neg_edges, short_edges, worst, sec,
                    no_sidecar ? (", " + std::to_string(no_sidecar) + " without sidecar").c_str() : "");
        std::fflush(stdout);
    }
    std::error_code ec;
    fs::remove(tmp, ec);
    return bad_total ? 1 : 0;
}
