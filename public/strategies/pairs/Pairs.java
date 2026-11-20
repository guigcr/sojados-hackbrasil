import java.util.ArrayList;
import java.util.Locale;
import java.util.Scanner;

class Pairs {
    public static void main(String[] args) {
        var x = new ArrayList<Double>();
        var y = new ArrayList<Double>();
        try (var input = new Scanner(System.in).useLocale(Locale.ROOT)) {
            while (input.hasNextDouble()) {
                x.add(input.nextDouble());
                y.add(input.nextDouble());
            }
        }
        int train = x.size() / 2, window = 20;
        if (train < window) throw new IllegalArgumentException("Need 40 rows");
        double mx = 0, my = 0;
        for (int i = 0; i < train; i++) {
            mx += x.get(i) / train;
            my += y.get(i) / train;
        }
        double covariance = 0, variance = 0;
        for (int i = 0; i < train; i++) {
            covariance += (x.get(i) - mx) * (y.get(i) - my);
            variance += (x.get(i) - mx) * (x.get(i) - mx);
        }
        if (variance <= 0) throw new IllegalArgumentException("X is constant");
        double beta = covariance / variance, alpha = my - beta * mx;
        double[] spread = new double[x.size()];
        for (int i = 0; i < spread.length; i++)
            spread[i] = y.get(i) - alpha - beta * x.get(i);

        int side = 0;
        System.out.println("row,z,side,pnl");
        for (int t = train; t < spread.length; t++) {
            double mean = 0, sumSquares = 0;
            for (int i = t-window; i < t; i++) mean += spread[i] / window;
            for (int i = t-window; i < t; i++)
                sumSquares += (spread[i] - mean) * (spread[i] - mean);
            double sd = Math.sqrt(sumSquares / (window - 1));
            double z = sd > 1e-12 ? (spread[t] - mean) / sd : 0;
            double pnl = side * (spread[t] - spread[t-1]);
            if (side == 0) side = z < -2 ? 1 : z > 2 ? -1 : 0;
            else if (side * z >= 0) side = 0;
            System.out.printf(Locale.ROOT, "%d,%.8f,%d,%.8f%n", t, z, side, pnl);
        }
    }
}
