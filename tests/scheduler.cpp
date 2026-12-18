#include "../native/schedule.hpp"
#include <cassert>
#include <random>
#include <iostream>

Job job(unsigned id, unsigned n, Micros end=10000) {
    return {id, 0, end, std::vector<std::int64_t>(n,1)};
}
int main() {
    Config c{Policy::length,3,256,32,100,1000,100,1};
    Queue q{job(1,120),job(2,8),job(3,9),job(4,10)};
    assert((select_batch(q,c,1)==std::vector<std::size_t>{1,2,3}));
    assert((select_batch(q,c,1000)==std::vector<std::size_t>{0}));
    q.back().deadline = 30;
    c.batch = 1;
    assert((select_batch(q,c,1)==std::vector<std::size_t>{3}));
    c.policy=Policy::fifo; c.batch=3;
    assert((select_batch(q,c,0)==std::vector<std::size_t>{0,1}));
    c.policy=Policy::single;
    assert((select_batch(q,c,0)==std::vector<std::size_t>{0}));
    assert(select_batch({},c,0).empty());
    std::mt19937 rng(2026);
    for (int run=0;run<5000;++run) {
        c.policy = static_cast<Policy>(rng()%3);
        c.batch = 1+rng()%12; c.budget=256+rng()%1024;
        Queue random;
        for (unsigned i=0,n=1+rng()%32;i<n;++i) random.push_back(job(i,2+rng()%255,1+rng()%30000));
        auto selected=select_batch(random,c,rng()%2000);
        assert(!selected.empty() && selected.size()<=c.batch);
        assert(std::is_sorted(selected.begin(),selected.end()));
        assert(std::adjacent_find(selected.begin(),selected.end())==selected.end());
        std::size_t width=0;
        for(auto i:selected) width=std::max(width,random.at(i).tokens.size());
        assert(width*selected.size()<=c.budget);
    }
    std::cout<<"scheduler cases and 5000 seeded invariant checks passed\n";
}
