#include <deque>
#include <iostream>
#include <numeric>
#include <sstream>
#include <string>

int main() {
    std::deque<double> closes;
    for (std::string line; std::getline(std::cin, line);) {
        std::istringstream candle(line);
        std::string field;
        for (int i = 0; i < 5; ++i) std::getline(candle, field, ',');
        closes.push_back(std::stod(field));
        if (closes.size() > 20) closes.pop_front();
        const bool invested = closes.size() == 20 &&
            std::accumulate(closes.end() - 5, closes.end(), 0.0) / 5 >
            std::accumulate(closes.begin(), closes.end(), 0.0) / 20;
        std::cout << invested << std::endl;
    }
}
