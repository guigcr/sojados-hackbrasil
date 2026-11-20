#include <cmath>
#include <iomanip>
#include <iostream>
#include <vector>

int main() {
    std::vector<double> x, y;
    for (double a, b; std::cin >> a >> b;) {
        x.push_back(a);
        y.push_back(b);
    }
    const auto train = x.size() / 2;
    constexpr int window = 20;
    if (train < window) return 1;
    double mx = 0, my = 0;
    for (size_t i = 0; i < train; ++i) {
        mx += x[i] / train;
        my += y[i] / train;
    }
    double covariance = 0, variance = 0;
    for (size_t i = 0; i < train; ++i) {
        covariance += (x[i] - mx) * (y[i] - my);
        variance += (x[i] - mx) * (x[i] - mx);
    }
    if (variance <= 0) return 1;
    const double beta = covariance / variance, alpha = my - beta * mx;
    std::vector<double> spread;
    for (size_t i = 0; i < x.size(); ++i)
        spread.push_back(y[i] - alpha - beta * x[i]);

    int side = 0;
    std::cout << "row,z,side,pnl\n" << std::fixed << std::setprecision(8);
    for (size_t t = train; t < x.size(); ++t) {
        double mean = 0, sumSquares = 0;
        for (size_t i = t-window; i < t; ++i) mean += spread[i] / window;
        for (size_t i = t-window; i < t; ++i)
            sumSquares += (spread[i] - mean) * (spread[i] - mean);
        const double sd = std::sqrt(sumSquares / (window - 1));
        const double z = sd > 1e-12 ? (spread[t] - mean) / sd : 0;
        const double pnl = side * (spread[t] - spread[t-1]);
        if (side == 0) side = z < -2 ? 1 : z > 2 ? -1 : 0;
        else if (side * z >= 0) side = 0;
        std::cout << t << ',' << z << ',' << side << ',' << pnl << '\n';
    }
}
