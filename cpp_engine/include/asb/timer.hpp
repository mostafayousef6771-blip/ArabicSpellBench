#pragma once

#include <chrono>

namespace asb {

class ScopedTimer {
public:
    using Clock = std::chrono::steady_clock;

    ScopedTimer() noexcept : start_(Clock::now()) {}

    void reset() noexcept {
        start_ = Clock::now();
    }

    double elapsed_microseconds() const noexcept {
        const auto now = Clock::now();
        return std::chrono::duration<double, std::micro>(now - start_).count();
    }

    double elapsed_milliseconds() const noexcept {
        return elapsed_microseconds() / 1000.0;
    }

private:
    Clock::time_point start_;
};

}  // namespace asb
