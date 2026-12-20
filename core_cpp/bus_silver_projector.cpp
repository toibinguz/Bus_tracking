#include "bus_native_common.hpp"

#include <algorithm>
#include <cfenv>
#include <unordered_map>
#include <vector>

namespace bus_native {

struct Match {
    double epoch;
    double s;
    double cross_track;
    int segment;
    int observation;
};

struct CandRaw {
    double d;
    double s;
    int seg;
};

struct ShapeModel {
    double kx = 0.0;
    double ky = 0.0;
    double total_len = 0.0;
    int n_segs = 0;

    std::vector<double> x1, y1, dx, dy, safe_lens_sq, seg_lens, cum_starts;
    std::vector<double> min_x, max_x, min_y, max_y;

    void build(int n_pts, const double* lats, const double* lons, const double* cums) {
        n_segs = std::max(0, n_pts - 1);
        double lat_sum = 0.0;
        for (int i = 0; i < n_pts; ++i) lat_sum += lats[i];
        double mean_lat = (n_pts > 0) ? (lat_sum / n_pts) : 0.0;
        kx = METERS_PER_DEG_LON_EQ * std::cos(mean_lat * PI / 180.0);
        ky = METERS_PER_DEG_LAT;
        total_len = (n_pts > 0) ? cums[n_pts - 1] : 0.0;

        x1.resize(n_segs); y1.resize(n_segs); dx.resize(n_segs); dy.resize(n_segs);
        safe_lens_sq.resize(n_segs); seg_lens.resize(n_segs); cum_starts.resize(n_segs);
        min_x.resize(n_segs); max_x.resize(n_segs); min_y.resize(n_segs); max_y.resize(n_segs);

        for (int i = 0; i < n_segs; ++i) {
            double sx1 = lons[i] * kx, sy1 = lats[i] * ky;
            double sx2 = lons[i + 1] * kx, sy2 = lats[i + 1] * ky;
            double sdx = sx2 - sx1, sdy = sy2 - sy1;
            double lsq = sdx * sdx + sdy * sdy;
            double slen = std::sqrt(lsq);

            x1[i] = sx1; y1[i] = sy1; dx[i] = sdx; dy[i] = sdy;
            safe_lens_sq[i] = std::max(lsq, 1e-6);
            seg_lens[i] = slen; cum_starts[i] = cums[i];
            min_x[i] = std::min(sx1, sx2); max_x[i] = std::max(sx1, sx2);
            min_y[i] = std::min(sy1, sy2); max_y[i] = std::max(sy1, sy2);
        }
    }

    std::vector<Match> candidates(double epoch, double lat, double lng, int index, int max_cands) const {
        double px = lng * kx, py = lat * ky;
        double pad = MAX_CORRIDOR_CT_M + 1e-4;
        std::vector<CandRaw> raw;
        raw.reserve(16);
        for (int i = 0; i < n_segs; ++i) {
            if (px < min_x[i] - pad || px > max_x[i] + pad || py < min_y[i] - pad || py > max_y[i] + pad) {
                continue;
            }
            double u = ((px - x1[i]) * dx[i] + (py - y1[i]) * dy[i]) / safe_lens_sq[i];
            if (u < 0.0) u = 0.0; else if (u > 1.0) u = 1.0;
            double d = std::hypot(px - x1[i] - u * dx[i], py - y1[i] - u * dy[i]);
            if (d <= MAX_CORRIDOR_CT_M) {
                raw.push_back({d, cum_starts[i] + u * seg_lens[i], i});
            }
        }
        if (raw.empty()) return {};
        std::stable_sort(raw.begin(), raw.end(), [](const CandRaw& a, const CandRaw& b) { return a.d < b.d; });
        std::vector<Match> out;
        out.reserve(max_cands);
        for (const auto& c : raw) {
            bool dup = false;
            for (const auto& p : out) {
                if (std::abs(c.s - p.s) < 10.0) { dup = true; break; }
            }
            if (dup) continue;
            out.push_back({epoch, round1(c.s), round1(c.d), c.seg, index});
            if (static_cast<int>(out.size()) >= max_cands) break;
        }
        return out;
    }
};

struct CyclicCandidate {
    double u = 0.0;
    bool is_hub = false;
    int hub_id = -1;
    int dir_int = -1;
    double raw_s = 0.0;
    double cross_track = 0.0;
    int segment = -1;
    double epoch = 0.0;
    int alt_dir_int = -1;
    double alt_raw_s = 0.0;
    double alt_cross_track = 0.0;
    int alt_segment = -1;
};

struct CyclicMatchOut {
    bool valid = false;
    bool is_hub = false;
    int dir_int = -1;
    double raw_s = 0.0;
    double cross_track = 0.0;
    int segment = -1;
};

class CyclicCompressedHMM {
public:
    const ShapeModel* shapes[2] = {nullptr, nullptr};
    double a_bnd[2] = {0.0, 0.0};
    double b_bnd[2] = {0.0, 0.0};
    double interior_len[2] = {0.0, 0.0};
    bool has_both = false;
    double i0 = 0.0;
    double l_star = 0.0;
    double kx = 0.0;
    double ky = 0.0;

    double delta = HMM_TIEBREAK_DELTA;
    double hub_layover_max_sec = HMM_HUB_LAYOVER_MAX_SEC;
    double sigma = 15.0;
    int max_per_dir = 6;
    int window = 32;
    double horizon = 300.0;
    double backward_window_sec = 60.0;

    std::vector<CyclicCandidate> states;
    std::vector<double> scores;
    std::vector<std::vector<CyclicCandidate>> paths;
    std::vector<CyclicCandidate> best_path;
    bool has_last = false;
    double last_epoch = 0.0, last_lat = 0.0, last_lng = 0.0;
    int last_interior_dir = -1;

    bool has_pending = false;
    double pend_epoch = 0.0, pend_lat = 0.0, pend_lng = 0.0;
    std::vector<CyclicCandidate> pend_cands;
    std::vector<double> pend_em;

    CyclicCompressedHMM(
        const ShapeModel* sh_go, const ShapeModel* sh_re,
        double a_go, double b_go, double a_re, double b_re
    ) {
        const ShapeModel* in_sh[2] = {sh_go, sh_re};
        double in_a[2] = {a_go, a_re};
        double in_b[2] = {b_go, b_re};
        for (int d = 0; d < 2; ++d) {
            if (!in_sh[d]) continue;
            shapes[d] = in_sh[d];
            double len = in_sh[d]->total_len;
            if (in_b[d] > in_a[d] + 50.0) {
                a_bnd[d] = std::max(0.0, in_a[d]);
                b_bnd[d] = std::min(len, in_b[d]);
            } else {
                a_bnd[d] = 0.0;
                b_bnd[d] = len;
            }
            interior_len[d] = std::max(1.0, b_bnd[d] - a_bnd[d]);
        }
        has_both = (shapes[0] != nullptr) && (shapes[1] != nullptr);
        i0 = shapes[0] ? interior_len[0] : 0.0;
        l_star = (shapes[0] ? interior_len[0] : 0.0) + (shapes[1] ? interior_len[1] : 0.0);
        const ShapeModel* ref = shapes[0] ? shapes[0] : shapes[1];
        if (ref) { kx = ref->kx; ky = ref->ky; }
    }

    static double py_mod(double x, double m) {
        double r = std::fmod(x, m);
        if (r < 0.0) r += m;
        if (r >= m) r = 0.0;
        return r;
    }

    CyclicCandidate map_to_circle(int d, double s, double ct, int seg, double epoch) const {
        if (!has_both) {
            return {s, false, -1, d, s, ct, seg, epoch, -1, 0.0, 0.0, -1};
        }
        double a_d = a_bnd[d], b_d = b_bnd[d];
        if (d == 0) {
            if (s <= a_d && a_d > 0.0) {
                return {0.0, true, 0, 0, s, ct, seg, epoch, -1, 0.0, 0.0, -1};
            }
            if (s >= b_d && b_d < shapes[0]->total_len) {
                return {i0, true, 1, 0, s, ct, seg, epoch, -1, 0.0, 0.0, -1};
            }
            return {s - a_d, false, -1, 0, s, ct, seg, epoch, -1, 0.0, 0.0, -1};
        }
        if (s <= a_d && a_d > 0.0) {
            return {i0, true, 1, 1, s, ct, seg, epoch, -1, 0.0, 0.0, -1};
        }
        if (s >= b_d && b_d < shapes[1]->total_len) {
            return {0.0, true, 0, 1, s, ct, seg, epoch, -1, 0.0, 0.0, -1};
        }
        return {i0 + (s - a_d), false, -1, 1, s, ct, seg, epoch, -1, 0.0, 0.0, -1};
    }

    static CyclicCandidate merge_hub(const CyclicCandidate& ex, const CyclicCandidate& inc) {
        if (inc.cross_track < ex.cross_track) {
            if (inc.dir_int != ex.dir_int) {
                return {
                    inc.u, true, inc.hub_id,
                    inc.dir_int, inc.raw_s, inc.cross_track, inc.segment, inc.epoch,
                    ex.dir_int, ex.raw_s, ex.cross_track, ex.segment
                };
            }
            return {
                inc.u, true, inc.hub_id,
                inc.dir_int, inc.raw_s, inc.cross_track, inc.segment, inc.epoch,
                ex.alt_dir_int, ex.alt_raw_s, ex.alt_cross_track, ex.alt_segment
            };
        }
        if (inc.dir_int != ex.dir_int && (ex.alt_dir_int == -1 || inc.cross_track < ex.alt_cross_track)) {
            return {
                ex.u, true, ex.hub_id,
                ex.dir_int, ex.raw_s, ex.cross_track, ex.segment, ex.epoch,
                inc.dir_int, inc.raw_s, inc.cross_track, inc.segment
            };
        }
        return ex;
    }

    std::vector<CyclicCandidate> build_candidates(double epoch, double lat, double lng) const {
        std::vector<CyclicCandidate> out;
        out.reserve(14);
        bool has_hub[2] = {false, false};
        CyclicCandidate hubs[2];
        for (int d = 0; d < 2; ++d) {
            if (!shapes[d]) continue;
            auto matches = shapes[d]->candidates(epoch, lat, lng, 0, max_per_dir);
            for (const auto& m : matches) {
                auto cc = map_to_circle(d, m.s, m.cross_track, m.segment, epoch);
                if (cc.is_hub) {
                    int hid = cc.hub_id;
                    if (!has_hub[hid]) { hubs[hid] = cc; has_hub[hid] = true; }
                    else hubs[hid] = merge_hub(hubs[hid], cc);
                } else {
                    out.push_back(cc);
                }
            }
        }
        for (int hid = 0; hid < 2; ++hid) {
            if (has_hub[hid]) out.push_back(hubs[hid]);
        }
        return out;
    }

    std::vector<double> compute_emission(const std::vector<CyclicCandidate>& cands, double lat, double lng) const {
        int n = static_cast<int>(cands.size());
        std::vector<double> em(n, 0.0);
        if (has_last && lat == last_lat && lng == last_lng) return em;
        for (int i = 0; i < n; ++i) {
            double r = cands[i].cross_track / sigma;
            em[i] = -0.5 * r * r;
        }
        return em;
    }

    bool compute_transition(
        const CyclicCandidate& a, const CyclicCandidate& b,
        const std::vector<CyclicCandidate>& path_a,
        double epoch, double dt, double move, double& out_sc
    ) const {
        if (!has_both) {
            if (dt > STALE_DT_MAX_SEC) return false;
            double ds = b.u - a.u;
            if (!path_a.empty() && backward_window_sec > 0.0) {
                double max_r = -INF; bool found = false;
                for (const auto& p : path_a) {
                    if ((epoch - p.epoch) <= backward_window_sec) {
                        if (!found || p.u > max_r) { max_r = p.u; found = true; }
                    }
                }
                if (found && b.u < max_r - MAX_BACKWARD_JITTER_M) return false;
            }
            if (ds < -MAX_BACKWARD_JITTER_M) return false;
            double dist = std::max(0.0, ds);
            if (dist > dt * FRENET_MAX_SPEED_MPS + 3.0 * sigma) return false;
            out_sc = -std::abs(dist - move) / sigma - std::max(0.0, -ds) / sigma;
            return true;
        }

        if (a.is_hub && b.is_hub && a.hub_id == b.hub_id) {
            if (dt <= hub_layover_max_sec) { out_sc = 0.0; return true; }
            return false;
        }

        double max_dt = a.is_hub ? hub_layover_max_sec : STALE_DT_MAX_SEC;
        if (dt > max_dt) return false;

        double du = py_mod(b.u - a.u, l_star);
        double back = l_star - du;
        double max_fwd = dt * FRENET_MAX_SPEED_MPS + 3.0 * sigma;

        if (du <= max_fwd) {
            if (!a.is_hub && !b.is_hub && a.dir_int == b.dir_int && !path_a.empty() && backward_window_sec > 0.0) {
                double max_r = -INF; bool found = false;
                for (const auto& p : path_a) {
                    if (!p.is_hub && p.dir_int == a.dir_int && (epoch - p.epoch) <= backward_window_sec) {
                        if (!found || p.u > max_r) { max_r = p.u; found = true; }
                    }
                }
                if (found && b.u < max_r - MAX_BACKWARD_JITTER_M) return false;
            }
            if (a.is_hub || b.is_hub) {
                out_sc = -std::max(0.0, du - move - 3.0 * sigma) / sigma;
            } else {
                out_sc = -std::abs(du - move) / sigma;
            }
            return true;
        }
        if (back <= MAX_BACKWARD_JITTER_M && !a.is_hub && !b.is_hub && a.dir_int == b.dir_int) {
            out_sc = -std::abs(0.0 - move) / sigma - back / sigma;
            return true;
        }
        return false;
    }

    static bool projection_for_dir(const CyclicCandidate& st, int target_dir, int& od, double& os, double& oct, int& oseg) {
        if (st.dir_int == target_dir) {
            od = st.dir_int; os = st.raw_s; oct = st.cross_track; oseg = st.segment; return true;
        }
        if (st.alt_dir_int == target_dir) {
            od = st.alt_dir_int; os = st.alt_raw_s; oct = st.alt_cross_track; oseg = st.alt_segment; return true;
        }
        return false;
    }

    CyclicMatchOut readout(int d_hint) {
        int best_idx = 0;
        double best_sc = scores[0];
        for (int i = 1; i < static_cast<int>(scores.size()); ++i) {
            if (scores[i] > best_sc) { best_sc = scores[i]; best_idx = i; }
        }

        int best_go_i = -1, best_re_i = -1;
        double best_go_sc = -INF, best_re_sc = -INF;
        for (int i = 0; i < static_cast<int>(states.size()); ++i) {
            if (states[i].is_hub) continue;
            if (states[i].dir_int == 0 && scores[i] > best_go_sc) { best_go_sc = scores[i]; best_go_i = i; }
            else if (states[i].dir_int == 1 && scores[i] > best_re_sc) { best_re_sc = scores[i]; best_re_i = i; }
        }

        int chosen = best_idx;
        if (best_go_i != -1 && best_re_i != -1 && !states[best_idx].is_hub) {
            if (std::abs(best_go_sc - best_re_sc) < delta) {
                if (d_hint == 0) chosen = best_go_i;
                else if (d_hint == 1) chosen = best_re_i;
            }
        }

        best_path = paths[chosen];
        const auto& st = states[chosen];
        int od = st.dir_int, oseg = st.segment;
        double os = st.raw_s, oct = st.cross_track;

        if (st.is_hub) {
            bool picked = false;
            if ((last_interior_dir == 0 || last_interior_dir == 1) && d_hint != (1 - last_interior_dir)) {
                picked = projection_for_dir(st, last_interior_dir, od, os, oct, oseg);
            }
            if (!picked && (d_hint == 0 || d_hint == 1)) {
                picked = projection_for_dir(st, d_hint, od, os, oct, oseg);
            }
        } else {
            last_interior_dir = od;
        }
        return {true, st.is_hub, od, os, oct, oseg};
    }

    CyclicMatchOut commit(
        const std::vector<CyclicCandidate>& new_cands,
        const std::vector<double>& new_scores,
        std::vector<std::vector<CyclicCandidate>>& new_paths,
        double epoch, double lat, double lng, int d_hint
    ) {
        double max_sc = -INF;
        states.clear(); scores.clear(); paths.clear();
        for (int j = 0; j < static_cast<int>(new_scores.size()); ++j) {
            if (std::isfinite(new_scores[j])) {
                states.push_back(new_cands[j]);
                scores.push_back(new_scores[j]);
                paths.push_back(std::move(new_paths[j]));
                if (new_scores[j] > max_sc) max_sc = new_scores[j];
            }
        }
        for (double& sc : scores) sc -= max_sc;
        has_last = true; last_epoch = epoch; last_lat = lat; last_lng = lng;
        has_pending = false;
        return readout(d_hint);
    }

    CyclicMatchOut update(double epoch, double lat, double lng, int d_hint) {
        if (!shapes[0] && !shapes[1]) return {};
        if (has_last && epoch <= last_epoch) {
            if (states.empty()) return {};
            return readout(d_hint);
        }

        auto cands = build_candidates(epoch, lat, lng);
        if (cands.empty()) return {};

        double dt = has_last ? (epoch - last_epoch) : 0.0;
        double move = has_last ? std::hypot((lng - last_lng) * kx, (lat - last_lat) * ky) : 0.0;
        auto em = compute_emission(cands, lat, lng);

        bool in_hub = !best_path.empty() && best_path.back().is_hub;
        double stale_lim = in_hub ? hub_layover_max_sec : STALE_DT_MAX_SEC;
        if (states.empty() || (has_last && dt > stale_lim)) {
            if (!states.empty()) last_interior_dir = -1;
            std::vector<std::vector<CyclicCandidate>> init_paths(cands.size());
            for (size_t i = 0; i < cands.size(); ++i) init_paths[i] = {cands[i]};
            return commit(cands, em, init_paths, epoch, lat, lng, d_hint);
        }

        int n_c = static_cast<int>(cands.size());
        std::vector<double> new_scores(n_c, -INF);
        std::vector<std::vector<CyclicCandidate>> new_paths(n_c);
        bool any_valid = false;

        for (int j = 0; j < n_c; ++j) {
            double best_opt = -INF;
            int best_p = -1;
            for (int i = 0; i < static_cast<int>(states.size()); ++i) {
                double tsc = 0.0;
                if (compute_transition(states[i], cands[j], paths[i], epoch, dt, move, tsc)) {
                    double opt = scores[i] + tsc;
                    if (opt > best_opt) { best_opt = opt; best_p = i; }
                }
            }
            if (best_p != -1 && std::isfinite(best_opt)) {
                any_valid = true;
                new_scores[j] = best_opt + em[j];
                if (cands[j].is_hub || states[best_p].is_hub) {
                    new_paths[j] = {cands[j]};
                } else {
                    const auto& pp = paths[best_p];
                    int keep = std::min(static_cast<int>(pp.size()), window - 1);
                    new_paths[j].assign(pp.end() - keep, pp.end());
                    new_paths[j].push_back(cands[j]);
                    while (new_paths[j].size() > 2 && (epoch - new_paths[j].front().epoch) > horizon) {
                        new_paths[j].erase(new_paths[j].begin());
                    }
                }
            }
        }

        if (any_valid) {
            return commit(cands, new_scores, new_paths, epoch, lat, lng, d_hint);
        }

        if (has_pending) {
            double r_dt = epoch - pend_epoch;
            if (r_dt > 0.0 && r_dt <= STALE_DT_MAX_SEC) {
                double r_move = std::hypot((lng - pend_lng) * kx, (lat - pend_lat) * ky);
                std::vector<double> rec_scores(n_c, -INF);
                std::vector<std::vector<CyclicCandidate>> rec_paths(n_c);
                bool confirmed = false;
                for (int j = 0; j < n_c; ++j) {
                    double best_opt = -INF;
                    int best_i = -1;
                    for (int i = 0; i < static_cast<int>(pend_cands.size()); ++i) {
                        std::vector<CyclicCandidate> single_p = {pend_cands[i]};
                        double tsc = 0.0;
                        if (!compute_transition(pend_cands[i], cands[j], single_p, epoch, r_dt, r_move, tsc)) continue;
                        double du = has_both ? py_mod(cands[j].u - pend_cands[i].u, l_star) : (cands[j].u - pend_cands[i].u);
                        double max_rec_fwd = r_dt * FRENET_MAX_SPEED_MPS + 3.0 * sigma;
                        if ((du >= 30.0 && du <= max_rec_fwd) || cands[j].is_hub) {
                            double opt = pend_em[i] + tsc;
                            if (opt > best_opt) { best_opt = opt; best_i = i; }
                        }
                    }
                    if (best_i != -1 && std::isfinite(best_opt)) {
                        confirmed = true;
                        rec_scores[j] = best_opt + em[j];
                        if (cands[j].is_hub) rec_paths[j] = {cands[j]};
                        else rec_paths[j] = {pend_cands[best_i], cands[j]};
                    }
                }
                if (confirmed) {
                    last_interior_dir = -1;
                    return commit(cands, rec_scores, rec_paths, epoch, lat, lng, d_hint);
                }
            }
        }

        has_pending = true;
        pend_epoch = epoch; pend_lat = lat; pend_lng = lng;
        pend_cands = std::move(cands);
        pend_em = std::move(em);
        return {};
    }
};

}  // namespace bus_native

extern "C" {

BUS_API void cpp_project_route_full(
    int n_go, const double* lat_go, const double* lon_go, const double* cum_go,
    int n_re, const double* lat_re, const double* lon_re, const double* cum_re,
    double a_go, double b_go, double a_re, double b_re,
    int n_st_dir, const int32_t* st_dir_ids, const int32_t* st_dir_vals,
    int n_pings,
    const int64_t* ping_ids, const int32_t* vehicle_ids, const double* epochs,
    const int32_t* raw_dirs, const double* lats, const double* lons, const int32_t* curr_st_ids,
    int32_t* out_count,
    int32_t* out_orig_idx, int32_t* out_dir, double* out_s, double* out_ct,
    int32_t* out_has_spd, double* out_spd
) {
    using namespace bus_native;
    (void)ping_ids;
    std::fesetround(FE_TONEAREST);
    ShapeModel shapes[2];
    bool has_shape[2] = {n_go >= 2, n_re >= 2};
    if (has_shape[0]) shapes[0].build(n_go, lat_go, lon_go, cum_go);
    if (has_shape[1]) shapes[1].build(n_re, lat_re, lon_re, cum_re);

    std::unordered_map<int32_t, int32_t> st_map;
    st_map.reserve(n_st_dir * 2 + 1);
    for (int i = 0; i < n_st_dir; ++i) st_map[st_dir_ids[i]] = st_dir_vals[i];

    int write_pos = 0;
    int i = 0;
    while (i < n_pings) {
        int32_t vid = vehicle_ids[i];
        int j = i;
        while (j < n_pings && vehicle_ids[j] == vid) ++j;

        CyclicCompressedHMM hmm(
            has_shape[0] ? &shapes[0] : nullptr,
            has_shape[1] ? &shapes[1] : nullptr,
            a_go, b_go, a_re, b_re
        );

        struct AccEv { int orig_idx; double ep; int dir; double s; double ct; bool is_hub; };
        std::vector<AccEv> accepted;
        accepted.reserve(j - i);

        double last_ep = -INF;
        bool has_ep = false;
        for (int k = i; k < j; ++k) {
            double ep = epochs[k];
            if (has_ep && ep == last_ep) continue;
            has_ep = true; last_ep = ep;
            int d_hint = -1;
            int32_t st_id = curr_st_ids[k];
            if (st_id != 0) {
                auto it = st_map.find(st_id);
                if (it != st_map.end()) d_hint = it->second;
            }
            if (d_hint == -1 && (raw_dirs[k] == 0 || raw_dirs[k] == 1)) d_hint = raw_dirs[k];

            auto res = hmm.update(ep, lats[k], lons[k], d_hint);
            if (res.valid && res.cross_track <= MAX_CORRIDOR_CT_M && (res.dir_int == 0 || res.dir_int == 1)) {
                accepted.push_back({k, ep, res.dir_int, res.raw_s, res.cross_track, res.is_hub});
            }
        }

        for (int a = 0; a < static_cast<int>(accepted.size()); ++a) {
            const auto& cur = accepted[a];
            out_orig_idx[write_pos] = cur.orig_idx;
            out_dir[write_pos] = cur.dir;
            out_s[write_pos] = cur.s;
            out_ct[write_pos] = cur.ct;
            out_has_spd[write_pos] = 0;
            out_spd[write_pos] = 0.0;
            if (a > 0 && !cur.is_hub) {
                const auto& prev = accepted[a - 1];
                if (!prev.is_hub) {
                    double dt = cur.ep - prev.ep;
                    double ds = round1(cur.s - prev.s);
                    if (dt > 0.0 && dt <= STALE_DT_MAX_SEC && cur.dir == prev.dir && ds >= -MAX_BACKWARD_JITTER_M) {
                        double cspd = round2(std::max(0.0, ds) / dt * 3.6);
                        if (cspd <= GPS_MAX_SPEED_KMPH) {
                            out_has_spd[write_pos] = 1;
                            out_spd[write_pos] = cspd;
                        }
                    }
                }
            }
            ++write_pos;
        }
        i = j;
    }
    *out_count = write_pos;
}

}  // extern "C"
