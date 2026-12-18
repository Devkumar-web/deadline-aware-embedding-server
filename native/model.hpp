#pragma once
#include "schedule.hpp"
#include <onnxruntime_cxx_api.h>
#include <cmath>
#include <stdexcept>

class Encoder {
    Ort::Env env{ORT_LOGGING_LEVEL_WARNING, "embedding"};
    Ort::SessionOptions opts;
    Ort::Session session{nullptr};
    Ort::MemoryInfo cpu = Ort::MemoryInfo::CreateCpu(OrtArenaAllocator, OrtMemTypeDefault);
public:
    Encoder(const char* file, int threads) {
        opts.SetIntraOpNumThreads(threads);
        opts.SetInterOpNumThreads(1);
        opts.AddConfigEntry("session.intra_op.allow_spinning", "0");
        session = Ort::Session(env, file, opts);
    }
    std::vector<std::vector<float>> run(const std::vector<Job>& jobs, std::size_t width) {
        const std::size_t count = jobs.size() * width;
        std::vector<std::int64_t> ids(count), mask(count), types(count);
        for (std::size_t i = 0; i < jobs.size(); ++i) {
            auto n = jobs[i].tokens.size();
            std::copy_n(jobs[i].tokens.begin(), n, ids.begin() + i * width);
            std::fill_n(mask.begin() + i * width, n, 1);
        }
        std::array<std::int64_t,2> shape{static_cast<std::int64_t>(jobs.size()), static_cast<std::int64_t>(width)};
        std::vector<Ort::Value> inputs;
        for (auto* v : {&ids, &mask, &types})
            inputs.push_back(Ort::Value::CreateTensor<std::int64_t>(cpu, v->data(), count, shape.data(), 2));
        const char* names[] = {"input_ids", "attention_mask", "token_type_ids"};
        const char* output[] = {"last_hidden_state"};
        auto result = session.Run(Ort::RunOptions{nullptr}, names, inputs.data(), 3, output, 1);
        auto dims = result[0].GetTensorTypeAndShapeInfo().GetShape();
        if (dims != std::vector<std::int64_t>{shape[0], shape[1], 384}) throw std::runtime_error("unexpected output shape");
        const float* hidden = result[0].GetTensorData<float>();
        std::vector<std::vector<float>> vectors(jobs.size(), std::vector<float>(384));
        for (std::size_t i = 0; i < jobs.size(); ++i) {
            auto& vec = vectors[i];
            // Dividing by token count before L2 normalization gives the same direction.
            for (std::size_t t = 0; t < jobs[i].tokens.size(); ++t)
                for (unsigned k = 0; k < 384; ++k) vec[k] += hidden[(i * width + t) * 384 + k];
            double norm = 0;
            for (float x : vec) norm += double(x) * x;
            if (!std::isfinite(norm) || norm <= 0) throw std::runtime_error("invalid pooled vector");
            for (auto& x : vec) x /= std::sqrt(norm);
        }
        return vectors;
    }
};
