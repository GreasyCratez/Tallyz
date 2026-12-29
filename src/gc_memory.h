// gc_memory.h - echo, reverb and loop buffers that can be emptied in one audio block, however long they are.
// The master copy lives in GreasyCratez-Handbook/shared/; each plugin carries a copy in src/. Change the master, then copy.
//
// Emptying a long buffer by writing zeros over it costs megabytes of memory traffic, all in the one block after a preset
// pick. Neither class here does that, and what comes out is the same, bit for bit, as after a real wipe.
//
// gc::Twin     for lines written one sample after another. It keeps two copies: clear() moves to the clean one, and
//              tend() cleans the other, a little every block. Reading and writing cost exactly what a plain buffer costs.
//                  echo.assign(n, 0.0f);     constructor or prepare() only: allocates 2 x n
//                  echo.tend(frames);        once a block, BEFORE anything is written in it. Never forget one: clear()
//                                            trusts it to know how much was written since the last clear()
//                  echo.clear(w);            w = where the next write goes (0 if the write position starts again too)
//                  x = echo[i]; echo[i] = x;
// gc::Memory   for buffers too long to keep twice, or written in any order. clear() marks its pieces as old. An old piece
//              reads as silence and is wiped when it is next written, or by tend(), whichever comes first.
//                  y = m[i]; m.put(i, y);    every access asks "is it old?": 5 to 30 % of a whole plugin in tight loops
//                  if (auto* p = m.clean())  so read through the plain pointer whenever no piece is old
//
// Check a plugin that uses Twin with a build made with -DGC_MEMORY_CHECK (it stops if a "clean" copy is not) and
// tools/ab_render.cpp against the build before. Not thread safe: audio thread only.
//
// SPDX-License-Identifier: MIT
// Copyright (c) 2026 GreasyCratez
#pragma once
#include <algorithm>
#include <cstddef>
#include <cstdint>
#include <vector>
#ifdef GC_MEMORY_CHECK
  #include <cstdio>
  #include <cstdlib>
#endif

#if defined(__GNUC__) || defined(__clang__)
  #define GC_RARELY(x) __builtin_expect(!!(x), 0)
  #define GC_COLD __attribute__((noinline, cold))
#else
  #define GC_RARELY(x) (x)
  #define GC_COLD
#endif

namespace gc {

template <class T>
class Twin {
public:
    Twin() = default;
    Twin(const Twin&) = delete;
    Twin& operator=(const Twin&) = delete;

    void assign(std::size_t n, T v) {
        a_.assign(n, v);
        b_.assign(n * sizeof(T) > kWipe ? n : 0, v);
        on_ = a_.data(); off_ = b_.data();
        n_ = n; start_ = since_ = last_ = from_ = left_ = 0;
    }
    T& operator[](std::size_t i) { return on_[i]; }
    const T& operator[](std::size_t i) const { return on_[i]; }
    std::size_t size() const { return n_; }
    bool empty() const { return n_ == 0; }

    void tend(int frames) {
        last_ = (std::size_t)frames;
        since_ = std::min(n_, since_ + last_);
        if (left_ != 0) sweep(std::min(left_, last_ * kPace));
    }
    void clear(std::size_t nextWrite = 0) {
        if (off_ == nullptr) std::fill(a_.begin(), a_.end(), T(0));      // short: simply wiped
        else {
            if (since_ <= left_) zero(on_, start_, since_);              // barely used: quicker than finishing the other copy
            else {
                sweep(left_);
                std::swap(on_, off_);
                from_ = start_; left_ = since_;
            }
        }
#ifdef GC_MEMORY_CHECK
        for (std::size_t i = 0; i < n_; ++i) if (on_[i] != T(0)) { std::printf("gc::Twin: not clean at %zu of %zu\n", i, n_); std::fflush(stdout); std::_Exit(99); }
#endif
        start_ = nextWrite;
        since_ = std::min(n_, last_);                                    // what is left of this block may still be written
    }

private:
    static constexpr std::size_t kWipe = 8192;       // bytes
    static constexpr std::size_t kPace = 8;          // values cleaned per frame: a clear() never has more than 1/9 left to do

    void sweep(std::size_t count) { zero(off_, from_, count); from_ = (from_ + count) % n_; left_ -= count; }
    void zero(T* p, std::size_t from, std::size_t count) {
        const std::size_t first = std::min(count, n_ - from);
        std::fill(p + from, p + from + first, T(0));
        std::fill(p, p + (count - first), T(0));
    }

    T* on_ = nullptr;
    T* off_ = nullptr;
    std::size_t n_ = 0;
    std::size_t start_ = 0, since_ = 0, last_ = 0;   // on_: written from start_, at most since_ values; frames in this block
    std::size_t from_ = 0, left_ = 0;                // off_: still dirty from from_, left_ values
    std::vector<T> a_, b_;
};

template <class T, int kShift = 8>                   // a piece is 1 << kShift values
class Memory {
public:
    void assign(std::size_t n, T v) {
        b_.assign(n, v);
        old_.assign((n + (std::size_t(1) << kShift) - 1) >> kShift, 0);
        left_ = next_ = 0;
    }
    // used: only the first `used` values can have been written since the last clear(). Leave it out if you do not know.
    void clear(std::size_t used = ~std::size_t(0)) {
        const std::size_t pieces = used >= b_.size() ? old_.size() : (used + (std::size_t(1) << kShift) - 1) >> kShift;
        std::fill(old_.begin(), old_.begin() + std::ptrdiff_t(pieces), std::uint8_t(1));
        left_ = (std::size_t)std::count(old_.begin(), old_.end(), std::uint8_t(1));
        next_ = 0;
#ifdef GC_MEMORY_CHECK
        for (std::size_t i = 0; i < b_.size(); ++i) if ((*this)[i] != T(0)) { std::printf("gc::Memory: not clean at %zu of %zu\n", i, b_.size()); std::fflush(stdout); std::_Exit(99); }
#endif
    }
    void tend() {                                    // once a block
        for (std::size_t k = 0; k < kTend && left_ != 0; ++k) {
            while (!old_[next_]) ++next_;            // all before next_ are clean
            wipe(next_);
        }
    }
    T operator[](std::size_t i) const { return GC_RARELY(left_ != 0) && old_[i >> kShift] ? T(0) : b_[i]; }
    void put(std::size_t i, T v) {
        if (GC_RARELY(left_ != 0) && old_[i >> kShift]) wipe(i >> kShift);
        b_[i] = v;
    }
    const T* clean() const { return left_ == 0 ? b_.data() : nullptr; }
    T* clean() { return left_ == 0 ? b_.data() : nullptr; }
    std::size_t size() const { return b_.size(); }
    bool empty() const { return b_.empty(); }

private:
    static constexpr std::size_t kTend = std::max<std::size_t>(1, 65536 / (sizeof(T) << kShift));      // 64 KB a block

    GC_COLD void wipe(std::size_t piece) {
        const std::size_t from = piece << kShift, to = std::min(b_.size(), from + (std::size_t(1) << kShift));
        std::fill(b_.begin() + std::ptrdiff_t(from), b_.begin() + std::ptrdiff_t(to), T(0));
        old_[piece] = 0;
        --left_;
    }
    std::vector<T> b_;
    std::vector<std::uint8_t> old_;                  // 1 = this piece still holds sound from before the last clear()
    std::size_t left_ = 0;                           // how many pieces are old; 0 = nothing to check
    std::size_t next_ = 0;
};

}  // namespace gc
