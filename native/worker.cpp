#include "model.hpp"
#include <chrono>
#include <condition_variable>
#include <iostream>
#include <iomanip>
#include <mutex>
#include <sstream>
#include <string>
#include <thread>

using namespace std::chrono;
Micros now_us() { return duration_cast<microseconds>(steady_clock::now().time_since_epoch()).count(); }
std::mutex output_mutex;
void emit(const std::string& json) {
    std::lock_guard lock(output_mutex);
    std::cout << json << '\n' << std::flush;
}
void status(const Job& j, const char* value) {
    emit("{\"id\":" + std::to_string(j.id) + ",\"status\":\"" + value + "\"}");
}

class Worker {
    const Config cfg;
    Encoder encoder;
    Queue queue;
    bool closing = false;
    std::mutex mutex;
    std::condition_variable changed;
    std::uint64_t batch_id = 0;

    void execute(std::vector<Job>& jobs) {
        const auto start = now_us();
        std::size_t width = 0;
        for (const auto& j : jobs) width = std::max(width, j.tokens.size());
        ++batch_id;
        try {
            auto vectors = encoder.run(jobs, width);
            auto done = now_us();
            for (std::size_t i = 0; i < jobs.size(); ++i) {
                const auto& j = jobs[i];
                std::ostringstream s;
                s << "{\"id\":" << j.id << ",\"status\":\"" << (done <= j.deadline ? "ok" : "late")
                  << "\",\"batch\":" << batch_id << ",\"batch_size\":" << jobs.size()
                  << ",\"width\":" << width << ",\"tokens\":" << j.tokens.size()
                  << ",\"queue_us\":" << start - j.arrived << ",\"inference_us\":" << done - start
                  << ",\"embedding\":[" << std::setprecision(9);
                for (std::size_t k = 0; k < vectors[i].size(); ++k) {
                    if (k) s << ',';
                    s << vectors[i][k];
                }
                s << "]}";
                emit(s.str());
            }
        } catch (const std::exception& e) {
            std::cerr << "inference failed: " << e.what() << '\n';
            for (const auto& j : jobs) status(j, "error");
        }
    }
public:
    Worker(Config c, const char* file) : cfg(c), encoder(file, c.threads) {}
    void submit(Job j) {
        {
            std::lock_guard lock(mutex);
            if (queue.size() >= cfg.capacity) { status(j, "full"); return; }
            queue.push_back(std::move(j));
        }
        changed.notify_one();
    }
    void close() {
        { std::lock_guard lock(mutex); closing = true; }
        changed.notify_one();
    }
    void loop() {
        std::unique_lock lock(mutex);
        for (;;) {
            changed.wait(lock, [&] { return closing || !queue.empty(); });
            auto now = now_us();
            for (auto it = queue.begin(); it != queue.end();) {
                if (it->deadline <= now) { status(*it, "expired"); it = queue.erase(it); }
                else ++it;
            }
            if (queue.empty()) { if (closing) return; continue; }
            auto picked = select_batch(queue, cfg, now);
            auto wake = queue.front().arrived + cfg.wait;
            for (const auto& j : queue) wake = std::min(wake, j.deadline - cfg.guard);
            // Spend the wait budget only while waiting could add members.
            if (!closing && cfg.policy != Policy::single && picked.size() < cfg.batch
                && picked.size() == queue.size() && now < wake) {
                changed.wait_for(lock, microseconds(wake - now));
                continue;
            }
            std::vector<Job> jobs;
            for (auto i : picked) jobs.push_back(std::move(queue[i]));
            for (auto it = picked.rbegin(); it != picked.rend(); ++it) queue.erase(queue.begin() + *it);
            lock.unlock();
            execute(jobs);
            lock.lock();
        }
    }
};

unsigned setting(const char* value, unsigned minimum, unsigned maximum) {
    std::string s(value);
    std::size_t end;
    auto n = std::stoul(s, &end);
    if (s.empty() || s.find_first_not_of("0123456789") != s.npos || end != s.size() || n < minimum || n > maximum)
        throw std::invalid_argument("invalid worker setting");
    return static_cast<unsigned>(n);
}
int main(int argc, char** argv) {
    try {
        if (argc != 11) throw std::invalid_argument("model policy batch budget capacity wait_us age_us guard_us threads protocol_version");
        std::string p(argv[2]);
        if (p != "single" && p != "fifo" && p != "length") throw std::invalid_argument("invalid policy");
        if (std::string(argv[10]) != "1") throw std::invalid_argument("unsupported protocol");
        Config cfg{p == "single" ? Policy::single : p == "fifo" ? Policy::fifo : Policy::length,
                   setting(argv[3],1,128), setting(argv[4],256,32768), setting(argv[5],1,2048),
                   setting(argv[6],0,1000000), setting(argv[7],0,1000000), setting(argv[8],0,1000000), static_cast<int>(setting(argv[9],1,128))};
        Worker worker(cfg, argv[1]);
        emit("{\"ready\":true}");
        std::thread runner(&Worker::loop, &worker);
        std::string line;
        while (std::getline(std::cin, line)) {
            std::istringstream input(line);
            Job j{};
            std::size_t n;
            if (!(input >> j.id >> j.deadline >> n) || n < 2 || n > 256) { status(j,"invalid"); continue; }
            j.tokens.resize(n);
            bool valid = true;
            for (auto& token : j.tokens)
                if (!(input >> token) || token < 0 || token >= 30522) { valid = false; break; }
            std::string extra;
            if (!valid || input >> extra) { status(j,"invalid"); continue; }
            j.arrived = now_us();
            worker.submit(std::move(j));
        }
        worker.close();
        runner.join();
    } catch (const std::exception& e) { std::cerr << e.what() << '\n'; return 1; }
}
