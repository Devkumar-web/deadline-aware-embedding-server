#pragma once
#include <algorithm>
#include <array>
#include <cstdint>
#include <deque>
#include <limits>
#include <vector>

using Micros = std::int64_t;
struct Job {
    std::uint64_t id;
    Micros arrived, deadline;
    std::vector<std::int64_t> tokens;
};
enum class Policy { single, fifo, length };
struct Config {
    Policy policy;
    std::size_t batch, budget, capacity;
    Micros wait, age, guard;
    int threads;
};
using Queue = std::deque<Job>;

inline unsigned bucket(std::size_t length) {
    unsigned result = 0;
    for (std::size_t cap = 16; cap < length; cap *= 2) ++result;
    return result;
}

// Queue order breaks ties. Aged requests become anchors in admission order.
inline std::vector<std::size_t> select_batch(const Queue& q, const Config& c, Micros now) {
    if (q.empty()) return {};
    if (c.policy == Policy::single) return {0};
    std::size_t anchor = 0;
    bool urgent = false;
    if (c.policy == Policy::length && now - q.front().arrived < c.age) {
        auto earliest = std::min_element(q.begin(), q.end(), [](const Job& a, const Job& b) {
            return a.deadline < b.deadline;
        });
        urgent = earliest->deadline - now <= c.guard;
        if (urgent) anchor = static_cast<std::size_t>(earliest - q.begin());
    }
    if (c.policy == Policy::length && !urgent && now - q.front().arrived < c.age) {
        std::array<unsigned, 5> counts{};
        for (const auto& job : q) ++counts.at(bucket(job.tokens.size()));
        for (std::size_t i = 1; i < q.size(); ++i)
            if (counts[bucket(q[i].tokens.size())] > counts[bucket(q[anchor].tokens.size())])
                anchor = i;
    }
    std::vector<std::size_t> picked;
    std::size_t longest = 0;
    if (urgent) {
        picked.push_back(anchor);
        longest = q[anchor].tokens.size();
    }
    for (std::size_t i = 0; i < q.size() && picked.size() < c.batch; ++i) {
        if (urgent && i == anchor) continue;
        if (c.policy == Policy::length && bucket(q[i].tokens.size()) != bucket(q[anchor].tokens.size())) continue;
        auto width = std::max(longest, q[i].tokens.size());
        if (width * (picked.size() + 1) > c.budget) break;
        longest = width;
        picked.push_back(i);
    }
    std::sort(picked.begin(), picked.end());
    return picked;
}
